import React, { useEffect, useRef, useState } from 'react';

export interface ModifierToken { id: number; text: string; start: number; end: number }
export interface ModifierEdge { from: number; to: number; label: string; dependency: string }
export interface ModifierGraph { tokens: ModifierToken[]; edges: ModifierEdge[]; truncated?: boolean }

export function ModifierGraphView({ graph }: { graph?: ModifierGraph }) {
  const [selected, setSelected] = useState<number | null>(null);
  const [geometry, setGeometry] = useState<{ width: number; height: number; centers: number[] }>({ width: 0, height: 0, centers: [] });
  const parent = useRef<HTMLDivElement>(null);
  const nodes = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    const update = () => {
      if (!parent.current) return;
      const box = parent.current.getBoundingClientRect();
      const centers = graph?.tokens.map((_, i) => {
        const rect = nodes.current[i]?.getBoundingClientRect();
        return rect ? rect.left - box.left + rect.width / 2 : 0;
      }) || [];
      setGeometry({ width: box.width, height: 55, centers });
    };
    update();
    const observer = new ResizeObserver(update);
    if (parent.current) observer.observe(parent.current);
    nodes.current.forEach(node => node && observer.observe(node));
    return () => observer.disconnect();
  }, [graph]);

  if (!graph?.tokens?.length) return null;
  const matches = graph.edges.filter(edge => selected === null || edge.from === selected || edge.to === selected);
  const selectedEdges = selected === null ? [] : graph.edges.filter(e => e.from === selected || e.to === selected);
  return <div className="space-y-3">
    <div className="flex flex-wrap items-baseline gap-2">
      <h3 className="text-sm font-black">修飾関係マップ</h3>
      <span className="text-xs text-slate-500 dark:text-purple-300">単語をタップすると係り先を強調します</span>
    </div>
    <div className="overflow-x-auto rounded-2xl border border-purple-200 dark:border-purple-800 p-3 bg-purple-50/70 dark:bg-[#160F27]">
      <div ref={parent} className="relative min-w-max">
        <svg aria-hidden="true" className="w-full block" height="55" viewBox={`0 0 ${Math.max(geometry.width, 1)} 55`} preserveAspectRatio="none">
          <defs><marker id="svoc-mod-arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M 0 0 L 6 3 L 0 6 z" fill="#7c3aed" /></marker></defs>
          {matches.map((edge, i) => {
            const x1 = geometry.centers[edge.from], x2 = geometry.centers[edge.to];
            if (x1 === undefined || x2 === undefined) return null;
            const top = Math.max(7, 39 - Math.abs(x2 - x1) * 0.11);
            const emphasized = selected !== null;
            return <path key={i} d={`M ${x1} 52 Q ${(x1 + x2) / 2} ${top} ${x2} 52`}
              fill="none" stroke={emphasized ? '#7c3aed' : '#a78bfa'} strokeWidth={emphasized ? 2.7 : 1.5}
              strokeOpacity={emphasized ? 1 : 0.5} markerEnd="url(#svoc-mod-arrow)" />;
          })}
        </svg>
        <div className="flex gap-1.5 items-start">
          {graph.tokens.map((token, i) => {
            const isRelated = selected !== null && (i === selected || selectedEdges.some(e => e.to === i || e.from === i));
            return <button key={token.id} type="button" ref={node => { nodes.current[i] = node; }}
              onClick={() => setSelected(current => current === i ? null : i)}
              className={`px-2 py-2 rounded-lg text-sm font-semibold border transition ${isRelated ? 'border-violet-500 bg-violet-200 text-violet-950 dark:bg-violet-800 dark:text-white' : 'border-purple-200 bg-white dark:border-purple-700 dark:bg-[#241936]'}`}
              aria-pressed={selected === i}>{token.text}</button>;
          })}
        </div>
      </div>
    </div>
    <div aria-live="polite" className="text-xs space-y-1">
      {selected !== null ? selectedEdges.length ? selectedEdges.map((edge, i) =>
        <p key={i}><strong>{graph.tokens[edge.from]?.text}</strong> → <strong>{graph.tokens[edge.to]?.text}</strong>：{edge.label}（{edge.dependency}）</p>
      ) : <p>この単語に対応する修飾関係は検出されませんでした。</p> :
        <p>矢印は依存関係モデルによる候補です。複数の線が重なって見える場合は単語をタップしてください。</p>}
      {graph.truncated && <p>長文のため、最初の70語のみ表示しています。</p>}
    </div>
  </div>;
}
