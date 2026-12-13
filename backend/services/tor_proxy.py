"""Private routing for incognito web searches: a local Tor client (free, runs from F:\local_ai_system\tor).
Search engines and websites then see a Tor exit address instead of your home IP. Started the first time an
incognito chat needs the web, stopped when Chotuu exits. If Tor can't start, incognito does NOT search directly."""
import atexit
import logging
import socket
import subprocess
import time
from pathlib import Path

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent.parent / "tor"
TOR_EXE = ROOT / "pkg" / "tor" / "tor.exe"
TORRC = ROOT / "torrc"
LOG = ROOT / "tor.log"
PORT = 9250
PROXY = f"socks5h://127.0.0.1:{PORT}"  # socks5h: the website name is looked up through Tor too, not by your PC
_proc = None


def _listening() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1):
            return True
    except OSError:
        return False


def _ready() -> bool:
    try:
        return "Bootstrapped 100%" in LOG.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def available() -> bool:
    return TOR_EXE.is_file() and TORRC.is_file()


def ensure(timeout: float = 90) -> bool:
    """True when Tor is up and connected (starts it if needed; the first start takes ~30-60 s)."""
    global _proc
    if not available():
        return False
    if _proc is None and not _listening():
        try:
            LOG.write_text("", encoding="utf-8")
            _proc = subprocess.Popen([str(TOR_EXE), "-f", str(TORRC)], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as e:
            logger.warning(f"Tor couldn't start: {e}")
            return False
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _listening() and (_ready() or _proc is None):
            return True
        time.sleep(1)
    return False


def stop():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
    _proc = None


atexit.register(stop)
