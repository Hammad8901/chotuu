"""
Code Executor Service - run generated Python code in a subprocess and report the files it produced
"""

import ast
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 60
HELPERS_DIR = str(Path(__file__).parent.parent / "doc_helpers")  # mandy_docs (markdown -> docx/pdf)


AUTORUN_MODULES = {
    "mandy_docs", "docx", "openpyxl", "pptx", "reportlab", "pypdf",
    "datetime", "math", "random", "string", "json", "re", "decimal", "fractions",
    "collections", "itertools", "functools", "statistics", "textwrap", "calendar", "enum", "dataclasses", "typing",
}
FORBIDDEN_NAMES = {"eval", "exec", "compile", "__import__", "open", "input", "breakpoint", "globals", "locals", "vars", "getattr", "setattr", "delattr"}


def check_autorun_safe(code: str):
    """Allowlist gate for code that runs without the user looking at it: document libraries and harmless
    stdlib only, no file/process access, no dunder escapes. Returns (ok, reason)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return True, ""  # let it run and fail normally so the auto-fix loop can repair it
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [(node.module or "").split(".")[0]] if node.level == 0 else ["<relative>"]
        else:
            mods = []
        for mod in mods:
            if mod not in AUTORUN_MODULES:
                return False, f"imports '{mod}'"
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            return False, f"uses '{node.id}'"
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return False, f"accesses '{node.attr}'"
    return True, ""


class CodeExecutor:
    """Execute generated Python code for document/file generation"""

    def __init__(self, output_dir: str = None):
        # Kept on F: (not %TEMP%) so files linked from saved chats survive cleanups and reboots
        self.output_dir = Path(output_dir) if output_dir else Path(__file__).parent.parent.parent / "data" / "outputs"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Code executor initialized. Output: {self.output_dir}")

    def _snapshot(self) -> Dict[str, float]:
        return {f.name: f.stat().st_mtime for f in self.output_dir.iterdir() if f.is_file()}

    def execute_code(self, code: str, extra_paths: List[str] = None) -> Dict:
        """Run code with OUTPUT_DIR as cwd; returns success, stdout, stderr and new/changed filenames"""
        preamble = (
            "import os, sys\n"
            f"OUTPUT_DIR = {str(self.output_dir)!r}\n"
            "os.chdir(OUTPUT_DIR)\n"
            f"sys.path[:0] = {[HELPERS_DIR] + list(extra_paths or [])!r}\n"
        )
        before = self._snapshot()

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(preamble + "\n" + code)
            script_path = f.name

        try:
            result = subprocess.run(
                [sys.executable, script_path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
            )
            success, stdout, stderr = result.returncode == 0, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            success, stdout, stderr = False, "", f"Code execution timed out (>{TIMEOUT_SECONDS}s)"
        finally:
            os.unlink(script_path)

        after = self._snapshot()
        files = sorted(name for name, mtime in after.items() if before.get(name) != mtime)

        if success:
            logger.info(f"Code executed successfully, files: {files}")
        else:
            logger.error(f"Execution failed: {stderr[-500:]}")
        return {"success": success, "stdout": stdout[-5000:], "stderr": stderr[-5000:], "files": files}

    def get_generated_files(self) -> list:
        return [str(f) for f in self.output_dir.glob("*") if f.is_file()]


_executor = None


def get_code_executor():
    """Get or create global code executor instance"""
    global _executor
    if _executor is None:
        _executor = CodeExecutor()
    return _executor
