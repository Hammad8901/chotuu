"""Semantic code search (Phase 2.5).

Index a project folder into code-aware chunks (Python functions/classes via ast, other languages in
blank-line-aligned blocks), embed them locally with Qwen3-Embedding through Ollama, and answer queries
with hybrid ranking: vector similarity (meaning) + SQLite FTS5 BM25 (exact names), fused with
reciprocal rank fusion. Re-indexing only touches files whose mtime/size changed. A compact project map
(folders -> files -> top-level symbols) gives the chat model directory-level knowledge."""

import ast
import logging
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import requests

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent.parent / "data" / "code_index.db"
OLLAMA_URL = "http://localhost:11434"
EMBED_MODEL = "qwen3-embedding:0.6b"
QUERY_INSTRUCT = "Instruct: Given a question about a codebase, retrieve the code that answers it\nQuery: "

CODE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java", ".kt", ".dart", ".go", ".rs", ".c", ".h",
    ".cpp", ".hpp", ".cs", ".php", ".rb", ".swift", ".sql", ".xml", ".html", ".css", ".scss", ".vue", ".svelte",
    ".sh", ".ps1", ".bat", ".yaml", ".yml", ".toml", ".json", ".md", ".gradle", ".xdbl", ".ini", ".cfg",
}
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env", "build", "dist", ".next", ".dart_tool",
    "target", "bin", "obj", ".idea", ".vscode", "coverage", ".pytest_cache", ".mypy_cache", "site-packages",
    "image_env", "backend_env", ".devtools", "models", ".tmp",
}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock"}
MAX_FILE_BYTES = 400_000
MAX_FILES = 20_000
CHUNK_LINES = 60
CHUNK_MAX_CHARS = 3000
EMBED_BATCH = 24


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_db():
    with _connect() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS codebases (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, root TEXT NOT NULL UNIQUE,
                status TEXT DEFAULT 'queued', progress TEXT DEFAULT '', files INTEGER DEFAULT 0,
                chunks INTEGER DEFAULT 0, indexed_at TEXT, error TEXT, map TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY, codebase_id INTEGER NOT NULL REFERENCES codebases(id) ON DELETE CASCADE,
                path TEXT NOT NULL, mtime REAL, size INTEGER, symbols TEXT DEFAULT '', UNIQUE(codebase_id, path));
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY, codebase_id INTEGER NOT NULL, file_id INTEGER NOT NULL
                    REFERENCES files(id) ON DELETE CASCADE,
                path TEXT, start_line INTEGER, end_line INTEGER, kind TEXT, symbol TEXT, text TEXT, vector BLOB);
            CREATE INDEX IF NOT EXISTS idx_chunks_cb ON chunks(codebase_id);
            CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file_id);
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                symbol, path, text, tokenize = "unicode61 tokenchars '_'");
        """)


# ------------------------------------------------------------------ chunking

def _python_chunks(text: str) -> tuple:
    """(chunks, top-level symbol names). Functions/classes as units; big classes split per method."""
    tree = ast.parse(text)
    lines = text.splitlines()
    chunks, symbols, covered = [], [], set()

    def add(node, kind, name):
        start = (node.decorator_list[0].lineno if getattr(node, "decorator_list", None) else node.lineno)
        end = node.end_lineno or node.lineno
        chunks.append((start, end, kind, name))
        covered.update(range(start, end + 1))

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(f"{node.name}()")
            add(node, "function", node.name)
        elif isinstance(node, ast.ClassDef):
            symbols.append(f"class {node.name}")
            size = (node.end_lineno or node.lineno) - node.lineno
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if size > 120 and methods:
                header_end = methods[0].lineno - 1
                chunks.append((node.lineno, max(node.lineno, header_end), "class", node.name))
                for m in methods:
                    add(m, "method", f"{node.name}.{m.name}")
            else:
                add(node, "class", node.name)
    # module-level code not inside any def/class (imports, constants, scripts)
    rest = [i for i in range(1, len(lines) + 1) if i not in covered and lines[i - 1].strip()]
    if rest:
        chunks += [(s, e, "module", "") for s, e in _windows_from_lines(rest)]
    return chunks, symbols


def _windows_from_lines(line_numbers: List[int]) -> List[tuple]:
    """Group sorted line numbers into contiguous-ish windows of up to CHUNK_LINES"""
    windows, start, prev = [], None, None
    for n in line_numbers:
        if start is None:
            start = prev = n
        elif n - prev > 3 or n - start >= CHUNK_LINES:
            windows.append((start, prev))
            start = n
        prev = n
    if start is not None:
        windows.append((start, prev))
    return windows


SYMBOL_RE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:public|private|protected|static|async|abstract|final|override|\s)*"
    r"(?:function\s+(\w+)|class\s+(\w+)|interface\s+(\w+)|def\s+(\w+)|func\s+(\w+)|fn\s+(\w+)"
    r"|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>"
    r"|(?:CREATE\s+(?:OR\s+REPLACE\s+)?(?:PROCEDURE|FUNCTION|TABLE|VIEW)\s+([\w.]+)))",
    re.IGNORECASE,
)


def _generic_chunks(text: str) -> tuple:
    """Blocks that start at symbol definitions or blank lines, capped at CHUNK_LINES"""
    lines = text.splitlines()
    chunks, symbols = [], []
    start, current_symbol = 1, ""
    for i, line in enumerate(lines, 1):
        m = SYMBOL_RE.match(line)
        name = next((g for g in m.groups() if g), "") if m else ""
        length = i - start
        boundary = (name and length >= 3) or length >= CHUNK_LINES or (not line.strip() and length >= CHUNK_LINES // 2)
        if boundary and i > start:
            chunks.append((start, i - 1, "block", current_symbol))
            start, current_symbol = i, ""
        if name:
            current_symbol = current_symbol or name
            if len(symbols) < 40:
                symbols.append(name)
    if start <= len(lines):
        chunks.append((start, len(lines), "block", current_symbol))
    return chunks, symbols


def chunk_file(rel_path: str, text: str) -> tuple:
    """-> (list of (start, end, kind, symbol, chunk_text), symbols)"""
    if rel_path.endswith(".py"):
        try:
            spans, symbols = _python_chunks(text)
        except (SyntaxError, ValueError):
            spans, symbols = _generic_chunks(text)
    else:
        spans, symbols = _generic_chunks(text)
    lines = text.splitlines()
    out = []
    for start, end, kind, symbol in spans:
        body = "\n".join(lines[start - 1:end]).strip()
        if not body:
            continue
        # very long functions: split further so each chunk stays embeddable
        for offset in range(0, len(body), CHUNK_MAX_CHARS):
            piece = body[offset:offset + CHUNK_MAX_CHARS]
            first = start + body[:offset].count("\n")
            out.append((first, min(end, first + piece.count("\n")), kind, symbol, piece))
    return out, symbols


# ------------------------------------------------------------------ embeddings

def embed(texts: List[str], query: bool = False) -> np.ndarray:
    if query:
        texts = [QUERY_INSTRUCT + t for t in texts]
    payload = {"model": EMBED_MODEL, "input": texts, "keep_alive": "10m"}
    if query:
        payload["options"] = {"num_gpu": 0}  # queries on CPU: never evict the chat model from VRAM
    resp = requests.post(f"{OLLAMA_URL}/api/embed", json=payload, timeout=300)
    resp.raise_for_status()
    vecs = np.asarray(resp.json()["embeddings"], dtype=np.float32)
    return vecs / np.maximum(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-8)


# ------------------------------------------------------------------ indexing

_jobs: Dict[int, threading.Thread] = {}
_matrix_cache: Dict[int, tuple] = {}  # codebase_id -> (version, ids, matrix)


def _set(codebase_id: int, **fields):
    with _connect() as con:
        cols = ", ".join(f"{k} = ?" for k in fields)
        con.execute(f"UPDATE codebases SET {cols} WHERE id = ?", (*fields.values(), codebase_id))


def _walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix.lower() in CODE_EXTS and name not in SKIP_FILES:
                yield p


def _build_map(con, codebase_id: int, name: str) -> str:
    rows = con.execute("SELECT path, symbols FROM files WHERE codebase_id = ? ORDER BY path", (codebase_id,)).fetchall()
    by_dir = defaultdict(list)
    for path, symbols in rows:
        folder, _, file = path.rpartition("/")
        by_dir[folder or "."].append((file, symbols))
    lines = [f"Project '{name}': {len(rows)} files"]
    for folder in sorted(by_dir):
        files = by_dir[folder]
        lines.append(f"{folder}/ ({len(files)} files)")
        for file, symbols in files[:25]:
            lines.append(f"  {file}" + (f" — {symbols[:120]}" if symbols else ""))
        if len(files) > 25:
            lines.append(f"  ... {len(files) - 25} more")
    text = "\n".join(lines)
    return text if len(text) <= 3500 else text[:3500].rsplit("\n", 1)[0] + "\n  ... (map truncated)"


def _index(codebase_id: int):
    with _connect() as con:
        name, root = con.execute("SELECT name, root FROM codebases WHERE id = ?", (codebase_id,)).fetchone()
    root_path = Path(root)
    t0 = time.time()
    try:
        _set(codebase_id, status="indexing", progress="scanning files...", error=None)
        disk = {}
        for p in _walk(root_path):
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size <= MAX_FILE_BYTES:
                disk[p.relative_to(root_path).as_posix()] = (p, st.st_mtime, st.st_size)
            if len(disk) >= MAX_FILES:
                break

        with _connect() as con:
            known = {path: (fid, mtime, size) for fid, path, mtime, size in
                     con.execute("SELECT id, path, mtime, size FROM files WHERE codebase_id = ?", (codebase_id,))}
            gone = [known[p][0] for p in known if p not in disk]
            for fid in gone:
                con.execute("DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE file_id = ?)", (fid,))
                con.execute("DELETE FROM files WHERE id = ?", (fid,))

        changed = [rel for rel, (_, mtime, size) in disk.items()
                   if rel not in known or known[rel][1] != mtime or known[rel][2] != size]
        for n, rel in enumerate(changed, 1):
            p, mtime, size = disk[rel]
            if n % 5 == 1 or n == len(changed):
                _set(codebase_id, progress=f"{n}/{len(changed)} changed files ({len(disk)} total)")
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if "\x00" in text[:2000]:
                continue  # binary
            pieces, symbols = chunk_file(rel, text)
            # embed with the file path as context so "where is the login view" can match by location too
            vectors = []
            for i in range(0, len(pieces), EMBED_BATCH):
                batch = pieces[i:i + EMBED_BATCH]
                vectors.extend(embed([f"File: {rel}\n{(sym + chr(10)) if sym else ''}{body}"
                                      for _, _, _, sym, body in batch]))
            with _connect() as con:
                row = con.execute("SELECT id FROM files WHERE codebase_id = ? AND path = ?", (codebase_id, rel)).fetchone()
                if row:
                    con.execute("DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE file_id = ?)", (row[0],))
                    con.execute("DELETE FROM chunks WHERE file_id = ?", (row[0],))
                    con.execute("UPDATE files SET mtime = ?, size = ?, symbols = ? WHERE id = ?",
                                (mtime, size, ", ".join(symbols[:15]), row[0]))
                    file_id = row[0]
                else:
                    file_id = con.execute(
                        "INSERT INTO files (codebase_id, path, mtime, size, symbols) VALUES (?, ?, ?, ?, ?)",
                        (codebase_id, rel, mtime, size, ", ".join(symbols[:15]))).lastrowid
                for (start, end, kind, sym, body), vec in zip(pieces, vectors):
                    cid = con.execute(
                        "INSERT INTO chunks (codebase_id, file_id, path, start_line, end_line, kind, symbol, text, vector)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (codebase_id, file_id, rel, start, end, kind, sym, body, vec.tobytes())).lastrowid
                    con.execute("INSERT INTO chunks_fts (rowid, symbol, path, text) VALUES (?, ?, ?, ?)",
                                (cid, sym, rel, body))

        with _connect() as con:
            files = con.execute("SELECT COUNT(*) FROM files WHERE codebase_id = ?", (codebase_id,)).fetchone()[0]
            chunks = con.execute("SELECT COUNT(*) FROM chunks WHERE codebase_id = ?", (codebase_id,)).fetchone()[0]
            project_map = _build_map(con, codebase_id, name)
        _matrix_cache.pop(codebase_id, None)
        _set(codebase_id, status="ready", files=files, chunks=chunks, map=project_map,
             indexed_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
             progress=f"{len(changed)} files updated in {time.time() - t0:.0f}s")
        logger.info(f"📂 Indexed '{name}': {files} files, {chunks} chunks, {len(changed)} changed, {time.time() - t0:.0f}s")
    except Exception as e:
        logger.error(f"❌ Indexing '{name}' failed: {e}", exc_info=True)
        _set(codebase_id, status="error", error=str(e)[:300])
    finally:
        _jobs.pop(codebase_id, None)


def resume_interrupted():
    """Restart indexes left 'indexing'/'queued' by a process that was closed mid-job"""
    with _connect() as con:
        stale = [r[0] for r in con.execute("SELECT id FROM codebases WHERE status IN ('indexing', 'queued')")]
    for codebase_id in stale:
        logger.info(f"📂 Resuming interrupted index #{codebase_id}")
        start_indexing(codebase_id)


def start_indexing(codebase_id: int):
    if codebase_id in _jobs:
        return
    _set(codebase_id, status="queued", progress="starting...")  # visible immediately, before the thread runs
    job = threading.Thread(target=_index, args=(codebase_id,), daemon=True)
    _jobs[codebase_id] = job
    job.start()


def add_codebase(root: str, name: str = "") -> Dict:
    path = Path(root).expanduser().resolve()
    if not path.is_dir():
        raise ValueError(f"Not a folder: {root}")
    if path == Path(path.anchor):
        raise ValueError("Pick a project folder, not a whole drive")
    with _connect() as con:
        row = con.execute("SELECT id FROM codebases WHERE root = ?", (str(path),)).fetchone()
        cid = row[0] if row else con.execute("INSERT INTO codebases (name, root) VALUES (?, ?)",
                                             (name.strip() or path.name, str(path))).lastrowid
    start_indexing(cid)
    return get(cid)


def delete_codebase(codebase_id: int):
    with _connect() as con:
        con.execute("DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE codebase_id = ?)", (codebase_id,))
        con.execute("DELETE FROM chunks WHERE codebase_id = ?", (codebase_id,))
        con.execute("DELETE FROM codebases WHERE id = ?", (codebase_id,))
    _matrix_cache.pop(codebase_id, None)


def get(codebase_id: int) -> Optional[Dict]:
    with _connect() as con:
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT id, name, root, status, progress, files, chunks, indexed_at, error FROM codebases"
                          " WHERE id = ?", (codebase_id,)).fetchone()
    return dict(row) if row else None


def list_codebases() -> List[Dict]:
    with _connect() as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(
            "SELECT id, name, root, status, progress, files, chunks, indexed_at, error FROM codebases ORDER BY name")]


def project_map(codebase_id: int) -> str:
    with _connect() as con:
        row = con.execute("SELECT map FROM codebases WHERE id = ?", (codebase_id,)).fetchone()
    return row[0] if row else ""


# ------------------------------------------------------------------ search

def _matrix(codebase_id: int):
    with _connect() as con:
        version = con.execute("SELECT indexed_at, chunks FROM codebases WHERE id = ?", (codebase_id,)).fetchone()
        cached = _matrix_cache.get(codebase_id)
        if cached and cached[0] == version:
            return cached[1], cached[2]
        rows = con.execute("SELECT id, vector FROM chunks WHERE codebase_id = ?", (codebase_id,)).fetchall()
    ids = np.array([r[0] for r in rows], dtype=np.int64)
    matrix = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), -1) if rows else np.zeros((0, 1))
    _matrix_cache[codebase_id] = (version, ids, matrix)
    return ids, matrix


def _fts_query(text: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text)][:12]
    return " OR ".join(f'"{w}"' for w in words)


def search(codebase_id: int, query: str, k: int = 8) -> List[Dict]:
    ids, matrix = _matrix(codebase_id)
    if not len(ids):
        return []
    ranks = defaultdict(float)
    sims = matrix @ embed([query], query=True)[0]
    for rank, idx in enumerate(np.argsort(-sims)[:40]):
        ranks[int(ids[idx])] += 1.0 / (60 + rank)
    fts = _fts_query(query)
    if fts:
        with _connect() as con:
            rows = con.execute(
                "SELECT f.rowid FROM chunks_fts f JOIN chunks c ON c.id = f.rowid "
                "WHERE chunks_fts MATCH ? AND c.codebase_id = ? ORDER BY bm25(chunks_fts, 4.0, 2.0, 1.0) LIMIT 40",
                (fts, codebase_id)).fetchall()
        for rank, (cid,) in enumerate(rows):
            ranks[cid] += 1.0 / (60 + rank)
    best = sorted(ranks, key=ranks.get, reverse=True)[:k]
    with _connect() as con:
        con.row_factory = sqlite3.Row
        rows = {r["id"]: dict(r) for r in con.execute(
            f"SELECT id, path, start_line, end_line, kind, symbol, text FROM chunks WHERE id IN ({','.join('?' * len(best))})",
            best)} if best else {}
    return [{**rows[c], "score": round(ranks[c], 4)} for c in best if c in rows]


def format_for_prompt(name: str, root: str, project_map_text: str, hits: List[Dict], budget: int = 9000) -> str:
    parts = [f"## Codebase: {name} ({root})",
             "Answer from this code. Cite locations as `path:line`. If the snippets don't contain the answer, "
             "say what you'd need to look at instead of guessing.",
             f"\n### Project map\n{project_map_text}", "\n### Most relevant code (hybrid semantic + keyword search)"]
    used = sum(len(p) for p in parts)
    for h in hits:
        block = f"\n`{h['path']}:{h['start_line']}-{h['end_line']}`" + (f" ({h['symbol']})" if h["symbol"] else "") + \
                f"\n```\n{h['text']}\n```"
        if used + len(block) > budget:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)
