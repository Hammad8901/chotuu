import React, { Suspense, lazy, useState } from 'react';
import { API_BASE } from '../config';

// loaded only when a reply actually contains code (keeps the first load small)
const CodeHighlight = lazy(() => import('./CodeHighlight'));

const RUNNABLE = new Set(['python', 'py']);
const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|(?<![\w*])\*[^*\s][^*]*\*(?![\w*]))/g;

function inline(text, keyBase = '') {
  return text.split(INLINE).filter(Boolean).map((part, i) => {
    const key = `${keyBase}-${i}`;
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={key} className="font-semibold text-ink">{part.slice(2, -2)}</strong>;
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={key} className="rounded bg-ink/[0.07] px-1.5 py-0.5 text-[0.85em] text-ink">{part.slice(1, -1)}</code>;
    }
    const link = part.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
    if (link && /^https?:\/\//.test(link[2])) {
      return <a key={key} href={link[2]} target="_blank" rel="noopener noreferrer" className="text-accent underline decoration-accent/40 underline-offset-2 hover:decoration-accent">{link[1]}</a>;
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) return <em key={key}>{part.slice(1, -1)}</em>;
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

function Markdown({ text }) {
  const lines = text.split('\n');
  return lines.map((line, i) => {
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) {
      const size = ['text-xl', 'text-lg', 'text-base', 'text-base'][h[1].length - 1];
      return <p key={i} role="heading" aria-level={h[1].length} className={`${size} mb-1 mt-4 font-semibold text-ink first:mt-0`}>{inline(h[2], i)}</p>;
    }
    const li = line.match(/^(\s*)([-*•]|\d+[.)])\s+(.*)$/);
    if (li) {
      const depth = Math.min(Math.floor(li[1].replace(/\t/g, '  ').length / 2), 3);
      const numbered = /\d/.test(li[2]);
      return (
        <div key={i} className="my-1 flex gap-2.5" style={{ paddingLeft: `${depth * 1.25}rem` }}>
          <span className={`shrink-0 ${numbered ? 'min-w-[1.2rem] text-right font-semibold text-accent' : 'mt-[0.55em] h-1.5 w-1.5 rounded-full bg-accent'}`}>
            {numbered ? li[2].replace(')', '.') : ''}
          </span>
          <span className="min-w-0">{inline(li[3], i)}</span>
        </div>
      );
    }
    if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) return <hr key={i} className="my-4 border-line" />;
    if (line.trim()) return <p key={i} className="my-1.5 leading-relaxed">{inline(line, i)}</p>;
    return <div key={i} className="h-1.5" />;
  });
}

function parseContent(text) {
  const parts = [];
  const re = /```(\w*)\n([\s\S]*?)```/g;
  let last = 0;
  let m;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) parts.push({ type: 'markdown', content: text.slice(last, m.index) });
    parts.push({ type: 'code', language: m[1] || 'text', content: m[2].replace(/\n$/, '') });
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push({ type: 'markdown', content: text.slice(last) });
  return parts;
}

function RunResult({ result, onFix }) {
  const { success, stdout, stderr, files = [], downloads = [] } = result;
  return (
    <div className={`border-t px-4 py-3 text-sm ${success ? 'border-ok/40 bg-ok/10' : 'border-danger/40 bg-danger/10'}`}>
      <div className={`mb-2 font-semibold ${success ? 'text-ok' : 'text-danger'}`}>{success ? 'Ran successfully' : 'Run failed'}</div>
      {downloads.length > 0 && (
        <div className="mb-2 flex flex-wrap gap-2">
          {downloads.map((href, i) => (
            <a key={href} href={`${API_BASE}${href}`} download className="rounded-lg bg-ok px-3 py-1.5 text-sm font-medium text-white hover:opacity-90">
              Download {files[i]}
            </a>
          ))}
        </div>
      )}
      {success && stdout?.trim() && <pre className="max-h-40 overflow-auto whitespace-pre-wrap font-mono text-xs text-soft">{stdout.trim()}</pre>}
      {!success && (
        <>
          <pre className="max-h-40 overflow-auto whitespace-pre-wrap font-mono text-xs text-danger">{stderr?.trim().split('\n').slice(-8).join('\n')}</pre>
          {onFix && (
            <button onClick={() => onFix(stderr || '')} className="mt-2 rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-onaccent hover:opacity-90">
              Ask Chotuu to fix it
            </button>
          )}
        </>
      )}
    </div>
  );
}

export default function MessageContent({ content, skills = [], onSend, collapseCode = false }) {
  const [copied, setCopied] = useState(-1);
  const [runs, setRuns] = useState({});

  const run = async (code, idx) => {
    setRuns(r => ({ ...r, [idx]: { running: true } }));
    try {
      const res = await fetch(`${API_BASE}/api/execute/code`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code, skills }),
      });
      const data = await res.json();
      setRuns(r => ({ ...r, [idx]: res.ok ? data : { success: false, stderr: data.detail || `HTTP ${res.status}` } }));
    } catch (e) {
      setRuns(r => ({ ...r, [idx]: { success: false, stderr: `Could not reach Chotuu's backend: ${e.message}` } }));
    }
  };

  const fix = (stderr) => onSend?.(`That code failed when I ran it. Fix it and give me the complete corrected code:\n\n${stderr.slice(-1500)}`);

  const copy = (code, idx) => {
    navigator.clipboard.writeText(code);
    setCopied(idx);
    setTimeout(() => setCopied(-1), 1800);
  };

  return (
    <div className="min-w-0 text-[15px] leading-relaxed text-ink">
      {parseContent(content).map((part, idx) => {
        if (part.type === 'markdown') return <Markdown key={idx} text={part.content} />;
        const lines = part.content.split('\n').length;
        const block = (
          <div className="code-block my-3 overflow-hidden rounded-xl border border-line bg-code">
            <div className="flex items-center justify-between gap-2 border-b border-white/10 px-4 py-2">
              <span className="font-mono text-xs text-white/60">{part.language}, {lines} {lines === 1 ? 'line' : 'lines'}</span>
              <div className="flex gap-1.5">
                {RUNNABLE.has(part.language.toLowerCase()) && !collapseCode && (
                  <button
                    onClick={() => run(part.content, idx)}
                    disabled={runs[idx]?.running}
                    className="rounded-md bg-white/10 px-2.5 py-1 text-xs text-white hover:bg-white/20 disabled:opacity-50"
                  >
                    {runs[idx]?.running ? 'Running…' : 'Run'}
                  </button>
                )}
                <button onClick={() => copy(part.content, idx)} className="rounded-md bg-white/10 px-2.5 py-1 text-xs text-white hover:bg-white/20">
                  {copied === idx ? 'Copied' : 'Copy'}
                </button>
              </div>
            </div>
            <div className="max-h-[28rem] overflow-auto px-4 py-3 text-[13px] leading-relaxed">
              <Suspense fallback={<pre className="m-0 whitespace-pre-wrap bg-transparent font-mono"><code>{part.content}</code></pre>}>
                <CodeHighlight code={part.content} language={part.language} />
              </Suspense>
            </div>
            {runs[idx] && !runs[idx].running && <RunResult result={runs[idx]} onFix={onSend ? fix : null} />}
          </div>
        );
        return collapseCode ? (
          <details key={idx} className="my-2 rounded-xl border border-line">
            <summary className="cursor-pointer select-none px-3 py-2 text-xs text-soft hover:text-ink">Show the code ({lines} lines)</summary>
            <div className="px-2 pb-2">{block}</div>
          </details>
        ) : (
          <React.Fragment key={idx}>{block}</React.Fragment>
        );
      })}
    </div>
  );
}
