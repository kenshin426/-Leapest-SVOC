import React, { useState } from 'react';
import { ModifierGraphView, type ModifierGraph } from './ModifierGraphView';
import { ArrowLeft, BookOpenCheck, FileText, ImagePlus, Loader2, Sparkles, AlertCircle } from 'lucide-react';

type Role = 'S' | 'V' | 'O' | 'C' | 'M' | 'OTHER';
interface Part { text: string; role: Role; explanation?: string }
interface Clause { title: string; sentence: string; pattern: string; parts: Part[]; explanation: string }
interface Sentence { original: string; pattern: string; translation: string; parts: Part[]; clauses: Clause[]; explanation: string; notes: string[]; modifierGraph?: ModifierGraph }
interface Analysis { extractedText: string; sentences: Sentence[]; warnings: string[] }
interface Extraction { extractedText: string; warnings: string[]; pages: {page:number;method:string;ocrConfidence:number|null;text:string}[] }
const roleStyles: Record<Role, string> = {
  S: 'bg-blue-100 text-blue-900 border-blue-300 dark:bg-blue-900/40 dark:text-blue-100',
  V: 'bg-red-100 text-red-900 border-red-300 dark:bg-red-900/40 dark:text-red-100',
  O: 'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-900/40 dark:text-emerald-100',
  C: 'bg-violet-100 text-violet-900 border-violet-300 dark:bg-violet-900/40 dark:text-violet-100',
  M: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-900/40 dark:text-amber-100',
  OTHER: 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-700 dark:text-white',
};
function Parts({ parts }: { parts: Part[] }) {
  return <div className="flex flex-wrap items-start gap-2">{parts.map((part, index) =>
    <div key={index} className={`rounded-xl border px-3 py-2 ${roleStyles[part.role]}`} title={part.explanation || ''}>
      <div className="text-base font-semibold whitespace-pre-wrap">{part.text}</div>
      <div className="text-[11px] font-black opacity-80 mt-1">{part.role === 'OTHER' ? 'その他' : part.role}</div>
      {part.explanation && <p className="text-[11px] font-normal mt-1 max-w-48">{part.explanation}</p>}
    </div>,
  )}</div>;
}
export function SvocAnalyzerScreen({ onBackToHome }: { onBackToHome: () => void }) {
  const [text, setText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<Extraction | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [result, setResult] = useState<Analysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  async function analyze(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setResult(null);
    if (!text.trim()) { setError(file ? '先に「画像・PDFから英文を抽出」を押して、読み取った英文を確認してください。' : '英文を入力してください。'); return; }
    if (file && file.size > 8 * 1024 * 1024) { setError('ファイルは8MB以下にしてください。'); return; }
    setLoading(true);
    try {
      const payload = new FormData();
      if (text.trim()) payload.append('text', text.trim());
      // The corrected text is the sole analysis input; prevent duplicate OCR.
      const response = await fetch('/api/svoc', { method: 'POST', body: payload });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || '解析に失敗しました。');
      setResult(data as Analysis);
    } catch (e) { setError(e instanceof Error ? e.message : '通信エラーが発生しました。'); }
    finally { setLoading(false); }
  }
  async function extractFile() {
    if (!file) return;
    if (file.size > 8 * 1024 * 1024) { setError('ファイルは8MB以下にしてください。'); return; }
    setError(''); setExtraction(null); setResult(null); setExtracting(true);
    try {
      const payload = new FormData();
      payload.append('file', file);
      const response = await fetch('/api/svoc-extract', { method: 'POST', body: payload });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || data.detail || '画像・PDFの読み取りに失敗しました。');
      const extracted = data as Extraction;
      setExtraction(extracted);
      setText(extracted.extractedText || '');
    } catch (e) {
      setError(e instanceof Error ? e.message : '通信エラーが発生しました。');
    } finally { setExtracting(false); }
  }
  return <main className="min-h-screen px-4 py-7 sm:p-9 pb-28 bg-[#FAF7FF] dark:bg-[#140E22] text-[#241738] dark:text-white">
    <div className="max-w-4xl mx-auto space-y-6">
      <header className="flex items-center gap-4">
        <button type="button" onClick={onBackToHome} className="rounded-xl border border-purple-200 dark:border-purple-700 p-2 bg-white dark:bg-[#261A3F]" aria-label="ホームへ戻る"><ArrowLeft /></button>
        <div><p className="text-xs text-[#8C6D32] dark:text-[#E4C988] font-black tracking-widest">ENGLISH STRUCTURE LAB</p>
          <h1 className="text-2xl sm:text-3xl font-black flex items-center gap-2"><BookOpenCheck /> SVOC構文解析</h1></div>
      </header>
      <form onSubmit={analyze} className="bg-white dark:bg-[#201633] rounded-3xl border border-purple-200 dark:border-purple-800 p-5 sm:p-7 shadow-sm space-y-4">
        <label className="block text-sm font-bold" htmlFor="svoc-text">英文を入力</label>
        <textarea id="svoc-text" value={text} onChange={e => setText(e.target.value)} rows={5} maxLength={6000}
          placeholder="The news made him very happy.&#10;または画像・PDFをアップロード" className="w-full rounded-2xl p-4 bg-purple-50/60 dark:bg-[#160F27] border border-purple-200 dark:border-purple-700 focus:outline-none focus:ring-2 focus:ring-purple-500 resize-y" />
        <label className="flex items-center gap-3 cursor-pointer border-2 border-dashed border-purple-300 dark:border-purple-700 rounded-2xl p-4 hover:bg-purple-50 dark:hover:bg-purple-900/20">
          {file?.type === 'application/pdf' ? <FileText /> : <ImagePlus />}
          <span className="text-sm font-bold break-all">{file ? file.name : '画像・PDFを選択（最大8MB）'}</span>
          <input type="file" accept="image/png,image/jpeg,image/webp,application/pdf" className="sr-only" onChange={e => { setFile(e.target.files?.[0] || null); setExtraction(null); setResult(null); }} />
        </label>
        {file && <div className="space-y-3">
          <button type="button" disabled={extracting || loading} onClick={extractFile}
            className="w-full py-3 rounded-2xl border border-purple-400 bg-purple-100 text-purple-950 hover:bg-purple-200 disabled:opacity-60 font-bold dark:bg-purple-900 dark:text-purple-100">
            {extracting ? '英文を読み取り中…' : '画像・PDFから英文を抽出'}
          </button>
          {extraction && <div className="rounded-xl border border-amber-300 dark:border-amber-700 p-3 bg-amber-50 dark:bg-amber-950/30 text-sm space-y-2">
            <strong>読み取り結果を入力欄に反映しました。原文と照合して誤字を修正してから解析してください。</strong>
            {extraction.pages.map(page => <p key={page.page}>{page.page}ページ目：{page.method}{page.ocrConfidence !== null ? `・OCR信頼度 ${page.ocrConfidence}/100（正確率ではありません）` : ''}</p>)}
            {extraction.warnings.map((warning,i) => <p className="text-amber-900 dark:text-amber-200" key={i}>⚠ {warning}</p>)}
          </div>}
        </div>}
        {file && <button type="button" className="text-xs underline" onClick={() => { setFile(null); setExtraction(null); }}>添付ファイルを取り消す</button>}
        <p className="text-xs text-slate-500 dark:text-purple-300">画像・PDFは無料のOCRサーバーに送信されます。読み取った英文を修正してから構文解析します。個人情報は入力しないでください。テスト版では結果を保存しません。</p>
        <button disabled={loading} type="submit" className="w-full flex items-center justify-center gap-2 rounded-2xl bg-purple-600 hover:bg-purple-500 disabled:opacity-60 text-white font-black py-3.5">
          {loading ? <Loader2 className="animate-spin" /> : <Sparkles />} {loading ? '解析中…' : '確認した英文をSVOC解析する'}
        </button>
        {error && <p role="alert" className="flex gap-2 text-red-600 dark:text-red-300 text-sm"><AlertCircle size={18}/>{error}</p>}
      </form>
      <div className="flex flex-wrap gap-2">{(['S','V','O','C','M','OTHER'] as Role[]).map(role =>
        <span key={role} className={`text-xs rounded-lg border px-3 py-1 font-bold ${roleStyles[role]}`}>{role === 'OTHER' ? 'その他' : role}</span>)}</div>
      {result && <section className="space-y-5" aria-label="解析結果">
        {result.warnings?.map((w, i) => <p key={i} className="text-sm rounded-xl bg-amber-50 dark:bg-amber-900/30 p-3">注意：{w}</p>)}
        {result.extractedText && <details className="bg-white dark:bg-[#201633] rounded-2xl p-4 border border-purple-200 dark:border-purple-800"><summary className="cursor-pointer font-bold">読み取った英文を確認</summary><p className="whitespace-pre-wrap mt-3">{result.extractedText}</p></details>}
        {result.sentences.map((item,i) => <article key={i} className="bg-white dark:bg-[#201633] rounded-3xl border border-purple-200 dark:border-purple-800 p-5 sm:p-7 shadow-sm space-y-4">
          <div className="flex justify-between gap-3"><h2 className="font-black text-lg">英文 {i+1}</h2><span className="text-xs font-black px-3 py-1 rounded-full bg-purple-100 text-purple-900 dark:bg-purple-900 dark:text-white">{item.pattern}</span></div>
          <p className="text-base sm:text-lg font-semibold">{item.original}</p><Parts parts={item.parts} />
          <ModifierGraphView graph={item.modifierGraph} />
          {item.translation && !item.translation.includes("翻訳を生成しません") && !item.translation.includes("日本語訳を生成しません") && <div className="border-t border-purple-100 dark:border-purple-800 pt-4"><h3 className="text-sm font-black">日本語訳</h3><p className="mt-1">{item.translation}</p></div>}
          <div><h3 className="text-sm font-black">文型・構文の解説</h3><p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap">{item.explanation}</p></div>
          {item.clauses?.map((clause,j) => <div key={j} className="rounded-2xl border border-purple-200 dark:border-purple-700 bg-purple-50/60 dark:bg-[#160F27] p-4 space-y-3">
            <h4 className="font-black text-sm">{clause.title} · {clause.pattern}</h4><p className="text-sm">{clause.sentence}</p><Parts parts={clause.parts}/><p className="text-sm">{clause.explanation}</p>
          </div>)}
          {item.notes?.length > 0 && <div className="text-sm"><strong>学習ポイント</strong><ul className="list-disc ml-5 mt-1 space-y-1">{item.notes.map((n,j)=><li key={j}>{n}</li>)}</ul></div>}
        </article>)}
        {result.sentences.length === 0 && <p>英文を検出できませんでした。入力内容を確認してください。</p>}
      </section>}
    </div>
  </main>;
}
