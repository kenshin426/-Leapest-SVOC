import type { IncomingMessage, ServerResponse } from 'node:http';
type VercelRequest = IncomingMessage;
type VercelResponse = ServerResponse;

const MAX_SIZE = 8 * 1024 * 1024;
const LIMIT = 6000;
const outputSchema = {
  type: 'OBJECT',
  properties: {
    extractedText: { type: 'STRING' },
    warnings: { type: 'ARRAY', items: { type: 'STRING' } },
    sentences: { type: 'ARRAY', items: {
      type: 'OBJECT',
      properties: {
        original: { type: 'STRING' }, pattern: { type: 'STRING' }, translation: { type: 'STRING' },
        explanation: { type: 'STRING' }, notes: { type: 'ARRAY', items: { type: 'STRING' } },
        parts: { type: 'ARRAY', items: { type: 'OBJECT', properties: { text: { type: 'STRING' }, role: { type: 'STRING' }, explanation: { type: 'STRING' } }, required: ['text','role','explanation'] } },
        clauses: { type: 'ARRAY', items: { type: 'OBJECT', properties: {
          title: { type: 'STRING' }, sentence: { type: 'STRING' }, pattern: { type: 'STRING' }, explanation: { type: 'STRING' },
          parts: { type: 'ARRAY', items: { type: 'OBJECT', properties: { text: { type: 'STRING' }, role: { type: 'STRING' }, explanation: { type: 'STRING' } }, required: ['text','role','explanation'] } }
        }, required: ['title','sentence','pattern','explanation','parts'] } }
      },
      required: ['original','pattern','translation','explanation','notes','parts','clauses']
    } }
  },
  required: ['extractedText','warnings','sentences']
};

export const config = { api: { bodyParser: false } };
function send(res: VercelResponse, code: number, obj: object) {
  res.statusCode = code;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(obj));
}
async function parseMultipart(req: VercelRequest) {
  const contentType = req.headers['content-type'] || '';
  if (!contentType.includes('multipart/form-data')) throw new Error('multipart/form-dataが必要です。');
  const chunks: Buffer[] = [];
  let total = 0;
  for await (const chunk of req) {
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    total += buf.length;
    if (total > MAX_SIZE + 80_000) throw new Error('ファイルサイズの上限は8MBです。');
    chunks.push(buf);
  }
  const request = new Request('http://localhost', { method: 'POST', headers: { 'content-type': contentType }, body: new Uint8Array(Buffer.concat(chunks)) });
  return request.formData();
}
export default async function handler(req: VercelRequest, res: VercelResponse) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') return send(res, 405, { error: 'POSTのみ使用できます。' });
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) return send(res, 503, { error: 'Gemini APIキーがサーバーに設定されていません。' });
  try {
    const form = await parseMultipart(req);
    const textValue = form.get('text');
    const plainText = typeof textValue === 'string' ? textValue.trim() : '';
    if (plainText.length > LIMIT) return send(res, 400, { error: '英文は6000文字以内にしてください。' });
    const file = form.get('file');
    const parts: Array<Record<string, unknown>> = [];
    if (plainText) parts.push({ text: 'ユーザー入力英文:\n' + plainText });
    if (file instanceof File && file.size > 0) {
      if (file.size > MAX_SIZE) return send(res, 413, { error: 'ファイルは8MB以下にしてください。' });
      if (!['image/png','image/jpeg','image/webp','application/pdf'].includes(file.type)) return send(res, 400, { error: '画像(PNG/JPEG/WebP)またはPDFのみ対応します。' });
      parts.push({ inline_data: { mime_type: file.type, data: Buffer.from(await file.arrayBuffer()).toString('base64') } });
    }
    if (!parts.length) return send(res, 400, { error: '英文かファイルを入力してください。' });
    parts.unshift({ text: `あなたは日本の高校英語の構文解析教師です。英文（画像またはPDFの場合はまず英文を正確に抽出）を解析し、日本語でJSON形式で答えてください。
最大10文を対象にしてください。原文の句読点・語順を保ってください。
主節をS（主語）V（述語動詞）O（目的語）C（補語）M（修飾語）、それ以外の連結語などはOTHERとし、語順どおりの連続する語句に分割します。
文型は第一〜第五文型（SV/SVC/SVO/SVOO/SVOC）を適用し、該当しない疑問文・省略文などは無理に分類せず説明します。
that/whichなどの関係詞節、名詞節、副詞節、分詞構文、不定詞節などはclausesに別途内部のSVOCMを示し、主節側では修飾対象を説明してください。
助動詞と動詞はVのまとまりとし、句動詞は必要に応じてまとめてください。
SVOCは学習用の一つの分析方法です。曖昧な構文ではwarningsに根拠と代替解釈を書き、不確かな場合は断定しないでください。
画像PDFに英文が複数あれば先頭10文を対象とし、読み取れない箇所は推測して補わずwarningsに記載してください。
extractedTextに解析対象の英文全体を入れ、notesには重要文法ポイントを簡潔に記載してください。
parts.roleはS,V,O,C,M,OTHERのいずれかです。` });
    const model = process.env.GEMINI_MODEL || 'gemini-2.5-flash';
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 50_000);
    let response: Response;
    try {
      response = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`, {
        method: 'POST', signal: controller.signal, headers: { 'Content-Type': 'application/json', 'x-goog-api-key': apiKey },
        body: JSON.stringify({ contents: [{ role: 'user', parts }], generationConfig: { responseMimeType: 'application/json', responseSchema: outputSchema, temperature: 0.15, maxOutputTokens: 8192 } }),
      });
    } finally { clearTimeout(timeout); }
    if (!response.ok) {
      console.error('Gemini request failed', response.status, (await response.text()).slice(0, 300));
      return send(res, 502, { error: response.status === 429 ? 'AIの利用上限に達しました。時間をおいて再試行してください。' : 'AI解析サービスに接続できませんでした。' });
    }
    const json = await response.json();
    const raw = json.candidates?.[0]?.content?.parts?.find((p: { text?: string }) => p.text)?.text;
    if (!raw) return send(res, 502, { error: 'AIの解析結果が空でした。' });
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.sentences) || !Array.isArray(parsed.warnings)) throw new Error('Invalid AI response');
    return send(res, 200, parsed);
  } catch (error) {
    console.error('SVOC analyzer failed', error instanceof Error ? error.message : 'unknown error');
    return send(res, 400, { error: error instanceof Error && /multipart|8MB|6000/.test(error.message) ? error.message : '解析に失敗しました。画像やPDFの内容を確認してください。' });
  }
}
