# The Password Lock: change it, remove it, or turn it back on

Chotuu asks for a password before it opens, on the PC and on the phone.
Until you unlock it, **nothing** works: no chats, memory, files, pictures, voice or chat connection.

---

## Everyday use

- Open `http://localhost:3000` (or `https://chotuu.local` on the phone) and you'll see **"Chotuu is locked"**.
- Type the password and press **Unlock**.
- That browser stays unlocked for **30 days**. After that it asks again.
- To lock it yourself, click the **🔒 padlock button** at the top right. It asks for the password again straight away.
- After **5 wrong tries in 5 minutes**, it refuses all tries for 5 minutes. This stops someone guessing.

---

## Change the password

1. Open **PowerShell** (Start menu → type `PowerShell` → Enter).
2. Paste this line and press Enter:

   ```
   F:\local_ai_system\backend_env\Scripts\python.exe F:\local_ai_system\backend\set_password.py
   ```

3. Type the new password (at least 6 characters) and press Enter. **Nothing appears while you type.** That's normal.
4. Type it again to confirm.
5. You'll see `Password set.` Every device is now logged out and must use the new password.

You don't need to restart Chotuu.

---

## Remove the lock completely

1. Open the folder `F:\local_ai_system\data\`.
2. Delete the file **`auth.json`**.
3. Refresh the Chotuu page. It opens with no password.

## Turn the lock back on later

Run the **Change the password** steps above. That creates `auth.json` again and the lock returns.

## Forgot the password?

There's no way to recover it (it isn't stored anywhere in readable form). Just set a new one with **Change the password**.

---

## How it works (for the curious)

| Piece | File | What it does |
|---|---|---|
| Password store | `data\auth.json` | Holds a **scrambled** form of the password (PBKDF2 hash with a random salt). The real password is not in it. Someone who copies this file still can't read the password. |
| Logged-in devices | `data\sessions.json` | One entry per unlocked browser. Delete this file to log **every** device out without changing the password. |
| Login logic | `backend\services\auth.py` | Checks the password, creates the 30-day session, counts wrong tries |
| Password tool | `backend\set_password.py` | The change-password tool you run above |
| Gatekeeper | `backend\main.py` (look for `require_login`) | Blocks every request from a browser that isn't unlocked |
| Lock screen | `frontend\src\components\AuthGate.jsx` | The "Chotuu is locked" page |
| Padlock button | `frontend\src\App.jsx` (look for `Lock Chotuu`) | The 🔒 button at the top |

### Settings you can change safely

All of these are at the top of `backend\services\auth.py`:

| Setting | Now | Meaning |
|---|---|---|
| `SESSION_DAYS` | `30` | How many days a browser stays unlocked |
| `MAX_FAILS` | `5` | Wrong tries allowed… |
| `FAIL_WINDOW` | `300` | …within this many seconds before the 5-minute block |

`MAX_FAILS` and `FAIL_WINDOW` sit on one line: `MAX_FAILS, FAIL_WINDOW = 5, 300`. Change the number, save the file,
and the backend picks it up on its own.

Don't change `ITERATIONS` or `COOKIE`. Doing so logs everyone out or breaks the saved password.
