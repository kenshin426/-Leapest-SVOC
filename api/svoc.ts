import type { IncomingMessage, ServerResponse } from 'node:http';
type VercelRequest = IncomingMessage;
type VercelResponse = ServerResponse;
export const config = { api: { bodyParser: false } };
function send(res: VercelResponse, code: number, obj: object) {
  res.statusCode = code;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(obj));
}
export default async function handler(req: VercelRequest, res: VercelResponse) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') return send(res, 405, { error: 'POSTのみ使用できます。' });
  const parserUrl = process.env.SVOC_PARSER_URL?.replace(/\/$/, '');
  if (!parserUrl) return send(res, 503, { error: 'SVOC_PARSER_URLが未設定です。無料構文解析サーバーのURLをVercel環境変数に設定してください。' });
  try {
    const chunks: Buffer[] = []; let total = 0;
    for await (const chunk of req) {
      const b = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      total += b.length;
      if (total > 8 * 1024 * 1024 + 80_000) return send(res, 413, { error: 'ファイルは8MB以下にしてください。' });
      chunks.push(b);
    }
    const contentType = req.headers['content-type'] || '';
    const upstream = await fetch(parserUrl + '/analyze', {
      method: 'POST',
      headers: { 'content-type': contentType },
      body: Buffer.concat(chunks) as unknown as BodyInit,
      signal: AbortSignal.timeout(55_000),
    });
    const data = await upstream.json().catch(() => ({}));
    return send(res, upstream.status, data as object);
  } catch (error) {
    console.error('SVOC parser proxy error', error instanceof Error ? error.message : 'unknown');
    return send(res, 502, { error: '無料構文解析サーバーに接続できません。起動状態を確認してください。' });
  }
}
