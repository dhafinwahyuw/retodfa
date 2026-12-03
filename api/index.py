"""
Vercel serverless entry point.

Di Vercel, file ini ada di /vercel/path0/api/index.py
Semua file di-deploy ke /vercel/path0/ sesuai includeFiles di vercel.json
"""
from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

# /vercel/path0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")

# Tambahkan root dan web ke sys.path supaya semua modul bisa diimport
for p in (ROOT, WEB):
    if p not in sys.path:
        sys.path.insert(0, p)

if TYPE_CHECKING:
    from flask import Flask
    app: Flask
else:
    from app import app  # type: ignore[import-not-found]  # web/app.py