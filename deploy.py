"""
Deploy script - jalankan: python deploy.py
Melakukan vercel deploy --prod dan print URL hasil.
"""
import subprocess
import sys
import os

TOKEN = os.environ.get("VERCEL_TOKEN", "") 
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

# Vercel CLI di-install global npm, ada di AppData\npm
NPM_BIN = os.path.join(os.environ.get("APPDATA", ""), "npm")
VERCEL_CMD = os.path.join(NPM_BIN, "vercel.cmd")
if not os.path.exists(VERCEL_CMD):
    VERCEL_CMD = "vercel"   # fallback

def run(cmd):
    print(f"\n>>> {' '.join(cmd)}\n")
    result = subprocess.run(
        cmd, cwd=PROJECT_DIR,
        capture_output=False,   # langsung print ke terminal
        text=True,
    )
    return result.returncode

def main():
    print("=" * 60)
    print("Vercel Deploy Script")
    print("=" * 60)

    rc = run([VERCEL_CMD, "deploy", "--prod", "--yes", "--token", TOKEN])

    if rc == 0:
        print("\n✓ Deploy BERHASIL!")
    else:
        print(f"\n✗ Deploy gagal (exit code {rc})")
        print("Jalankan manual: vercel deploy --prod --yes --token <TOKEN>")
        sys.exit(rc)

if __name__ == "__main__":
    main()
