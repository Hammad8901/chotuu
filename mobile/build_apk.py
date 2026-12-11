"""Builds F:\\local_ai_system\\mobile\\Chotuu.apk (a WebView wrapper) with the Android tools kept on F:\\android_build.
Run:  F:\\local_ai_system\\backend_env\\Scripts\\python.exe F:\\local_ai_system\\mobile\\build_apk.py
No Gradle needed: aapt2 -> javac -> d8 -> zipalign -> apksigner."""
import glob
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = Path(r"F:\android_build")
JDK = Path(glob.glob(str(TOOLS / "jdk_x" / "jdk-*"))[0])
BT = TOOLS / "sdk" / "build-tools" / "34.0.0"
ANDROID_JAR = TOOLS / "sdk" / "platforms" / "android-34" / "android.jar"
KEYSTORE = TOOLS / "chotuu.keystore"
BUILD = HERE / "build"
OUT = HERE / "Chotuu.apk"
ENV = {**os.environ, "JAVA_HOME": str(JDK), "TMP": r"F:\local_ai_system\.tmp", "TEMP": r"F:\local_ai_system\.tmp"}


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], env=ENV, capture_output=True, text=True, **kw)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-2500:])
        sys.exit(f"FAILED: {Path(str(cmd[0])).name}")
    return r


shutil.rmtree(BUILD, ignore_errors=True)
for d in ("gen", "obj", "dex"):
    (BUILD / d).mkdir(parents=True)

# icon: reuse the web app's icon
res = HERE / "res" / "mipmap-xxhdpi"
res.mkdir(parents=True, exist_ok=True)
shutil.copy(HERE.parent / "frontend" / "public" / "chotuu-192.png", res / "ic_launcher.png")

run([BT / "aapt2.exe", "compile", "--dir", HERE / "res", "-o", BUILD / "res.zip"])
run([BT / "aapt2.exe", "link", "-o", BUILD / "base.apk", "-I", ANDROID_JAR, "--manifest", HERE / "AndroidManifest.xml",
     "--min-sdk-version", "24", "--target-sdk-version", "34", BUILD / "res.zip", "--java", BUILD / "gen"])
sources = [*glob.glob(str(HERE / "src" / "**" / "*.java"), recursive=True), *glob.glob(str(BUILD / "gen" / "**" / "*.java"), recursive=True)]
run([JDK / "bin" / "javac.exe", "--release", "8", "-cp", ANDROID_JAR, "-d", BUILD / "obj", *sources])
classes = glob.glob(str(BUILD / "obj" / "**" / "*.class"), recursive=True)
run([BT / "d8.bat", "--release", "--min-api", "24", "--lib", ANDROID_JAR, "--output", BUILD / "dex", *classes])

with zipfile.ZipFile(BUILD / "base.apk", "a") as z:
    z.write(BUILD / "dex" / "classes.dex", "classes.dex")
run([BT / "zipalign.exe", "-f", "4", BUILD / "base.apk", BUILD / "aligned.apk"])

if not KEYSTORE.exists():  # a personal signing key for this app only (stays on this PC)
    run([JDK / "bin" / "keytool.exe", "-genkeypair", "-keystore", KEYSTORE, "-alias", "chotuu", "-keyalg", "RSA", "-keysize", "2048",
         "-validity", "10000", "-storepass", "chotuu-local", "-keypass", "chotuu-local", "-dname", "CN=Chotuu"])
run([BT / "apksigner.bat", "sign", "--ks", KEYSTORE, "--ks-pass", "pass:chotuu-local", "--key-pass", "pass:chotuu-local",
     "--out", OUT, BUILD / "aligned.apk"])
run([BT / "apksigner.bat", "verify", OUT])
print(f"OK: {OUT} ({OUT.stat().st_size // 1024} KB)")
