"""
Vercel serverless entry point.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")

for p in (ROOT, WEB):
    if p not in sys.path:
        sys.path.insert(0, p)

from app import app  # noqa: E402