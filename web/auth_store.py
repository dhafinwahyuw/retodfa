from __future__ import annotations

import json
import os
from pathlib import Path
from werkzeug.security import check_password_hash, generate_password_hash

# File users.json akan otomatis dibuat di folder web/
USERS_FILE = Path(__file__).resolve().parent / "users.json"


def _read_users() -> dict[str, str]:
    if not USERS_FILE.exists():
        return {}
    try:
        data = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_users(users: dict[str, str]) -> None:
    tmp_file = USERS_FILE.with_suffix(".json.tmp")
    tmp_file.write_text(json.dumps(users, indent=4), encoding="utf-8")
    os.replace(tmp_file, USERS_FILE)


def register_user(username: str, password: str) -> tuple[bool, str]:
    clean_user = username.strip()
    if len(clean_user) < 3:
        return False, "Username minimal 3 karakter."
    if len(password) < 6:
        return False, "Password minimal 6 karakter."

    users = _read_users()
    if clean_user in users:
        return False, "Username sudah terdaftar. Gunakan username lain."

    users[clean_user] = generate_password_hash(password)
    _write_users(users)
    return True, "Akun berhasil dibuat. Silakan Sign In."


def verify_user(username: str, password: str) -> tuple[bool, str]:
    clean_user = username.strip()
    if not clean_user or not password:
        return False, "Username dan password wajib diisi."

    users = _read_users()
    stored_hash = users.get(clean_user)
    if not stored_hash:
        return False, "Akun belum ada. Silakan Sign Up terlebih dahulu."

    if not check_password_hash(stored_hash, password):
        return False, "Password salah."

    return True, "Login berhasil."