import React, { useEffect, useRef } from 'react';
// Only the languages Chotuu actually shows (the full highlight.js is ~900 KB; this is a small fraction of that)
import hljs from 'highlight.js/lib/core';
import python from 'highlight.js/lib/languages/python';
import javascript from 'highlight.js/lib/languages/javascript';
import typescript from 'highlight.js/lib/languages/typescript';
import json from 'highlight.js/lib/languages/json';
import bash from 'highlight.js/lib/languages/bash';
import powershell from 'highlight.js/lib/languages/powershell';
import sql from 'highlight.js/lib/languages/sql';
import xml from 'highlight.js/lib/languages/xml';
import css from 'highlight.js/lib/languages/css';
import java from 'highlight.js/lib/languages/java';
import dart from 'highlight.js/lib/languages/dart';
import yaml from 'highlight.js/lib/languages/yaml';
import markdown from 'highlight.js/lib/languages/markdown';
import cpp from 'highlight.js/lib/languages/cpp';
import csharp from 'highlight.js/lib/languages/csharp';
import go from 'highlight.js/lib/languages/go';
import rust from 'highlight.js/lib/languages/rust';
import ini from 'highlight.js/lib/languages/ini';
import diff from 'highlight.js/lib/languages/diff';
import dos from 'highlight.js/lib/languages/dos';

Object.entries({ python, javascript, typescript, json, bash, powershell, sql, xml, css, java, dart, yaml, markdown, cpp,
  csharp, go, rust, ini, diff, dos }).forEach(([name, lang]) => hljs.registerLanguage(name, lang));
const ALIASES = { py: 'python', js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript', sh: 'bash',
  shell: 'bash', zsh: 'bash', ps1: 'powershell', html: 'xml', yml: 'yaml', md: 'markdown', 'c++': 'cpp', cs: 'csharp',
  golang: 'go', toml: 'ini', cmd: 'dos', bat: 'dos' };

// Colours come from the active theme (see .hljs-* rules in index.css)
export default function CodeHighlight({ code, language = 'text' }) {
  const ref = useRef(null);
  const lang = ALIASES[String(language).toLowerCase()] || String(language).toLowerCase();

  useEffect(() => {
    if (!ref.current) return;
    ref.current.removeAttribute('data-highlighted');
    ref.current.textContent = code;
    if (hljs.getLanguage(lang)) hljs.highlightElement(ref.current);
  }, [code, lang]);

  return (
    <pre className="m-0 bg-transparent font-mono">
      <code ref={ref} className={`hljs language-${lang}`}>{code}</code>
    </pre>
  );
}
