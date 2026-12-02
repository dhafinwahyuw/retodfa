"""
Launcher script: starts Flask web server + Cloudflare Tunnel
so the site is accessible both locally and via public URL.
"""
import subprocess
import sys
import os
import time
import signal

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(PROJECT_DIR, "web")
CLOUDFLARED = os.path.join(PROJECT_DIR, ".tools", "cloudflared.exe")
PYTHON = sys.executable
PORT = 5000


def main():
    print("=" * 60)
    print("  RE to DFA — Web Server + Public Tunnel")
    print("=" * 60)
    print()

    # Start Flask server
    print(f"[1/2] Starting Flask web server on port {PORT}...")
    flask_env = os.environ.copy()
    flask_process = subprocess.Popen(
        [PYTHON, os.path.join(WEB_DIR, "app.py")],
        cwd=PROJECT_DIR,
        env=flask_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(2)

    print(f"  ✓ Local:  http://localhost:{PORT}")
    print()

    # Start Cloudflare Tunnel
    print("[2/2] Starting Cloudflare Tunnel for public access...")
    tunnel_process = subprocess.Popen(
        [CLOUDFLARED, "tunnel", "--url", f"http://localhost:{PORT}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    # Wait for tunnel URL
    public_url = None
    deadline = time.time() + 30
    while time.time() < deadline:
        line = tunnel_process.stdout.readline()
        if not line:
            break
        line = line.strip()
        if "trycloudflare.com" in line:
            # Extract URL
            import re
            match = re.search(r'(https://[a-zA-Z0-9\-]+\.trycloudflare\.com)', line)
            if match:
                public_url = match.group(1)
                break

    print()
    print("=" * 60)
    if public_url:
        print(f"  ✓ Public URL: {public_url}")
    else:
        print("  ⚠ Tunnel URL belum terdeteksi. Cek output di bawah.")
    print(f"  ✓ Local URL:  http://localhost:{PORT}")
    print()
    print("  Tekan Ctrl+C untuk menghentikan server.")
    print("=" * 60)
    print()

    # Keep reading tunnel output
    try:
        while True:
            line = tunnel_process.stdout.readline()
            if not line:
                break
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        flask_process.terminate()
        tunnel_process.terminate()
        flask_process.wait()
        tunnel_process.wait()
        print("Server stopped.")


if __name__ == "__main__":
    main()
