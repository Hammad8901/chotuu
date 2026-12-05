"""Set or change Chotuu's login password (logs every device out).
    F:\\local_ai_system\\backend_env\\Scripts\\python.exe F:\\local_ai_system\\backend\\set_password.py
To remove the lock entirely, delete F:\\local_ai_system\\data\\auth.json."""

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from services import auth  # noqa: E402

first = getpass.getpass("New Chotuu password: ")
if len(first) < 6:
    sys.exit("Use at least 6 characters.")
if getpass.getpass("Type it again: ") != first:
    sys.exit("The two passwords don't match — nothing changed.")
auth.set_password(first)
print(f"Password set. Stored as a salted hash in {auth.AUTH_FILE}")
