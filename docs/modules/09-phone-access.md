# Module 9: Using Chotuu from your phone

## What it does
Your phone can use Chotuu over your home Wi-Fi. The PC does all the work; the phone is just the screen.

## How to use it
1. The phone must be on the **same Wi-Fi** as the PC, and Chotuu must be running on the PC.
2. On the phone, open **`https://chotuu.local`**.
3. If that doesn't open, use the backup address that **Chotuu.bat** prints in its window, such as `https://192.168.1.23`.
4. Log in with the password (see [HOW_TO_LOCK.md](../HOW_TO_LOCK.md)).

### First time only: remove the "not secure" warning
Chotuu makes its own security certificate. To make the phone trust it:
1. On the phone, open `https://chotuu.local/api/ca-cert`. It downloads `chotuu-ca.crt`.
2. **Android:** Settings → Security → Encryption & credentials → Install a certificate → CA certificate → pick the file.
   **iPhone:** open the file → Settings → Profile Downloaded → Install. Then Settings → General → About →
   Certificate Trust Settings → switch Chotuu on.

## Files
| File | What it does |
|---|---|
| `backend\services\tls_gateway.py` | The secure front door (port 443) that the phone talks to |
| `backend\services\local_name.py` | Announces the name `chotuu.local` on your Wi-Fi |
| `data\certs\` | Chotuu's certificates. Delete this folder to make new ones (you'll need to reinstall on the phone) |

## Good to know
- It only works **inside your home Wi-Fi**. It is not reachable from the internet.
- Windows Firewall must allow Python on **private** networks (Windows asks the first time).
