"""Test configuration.

Environment variables are set at import time, before `app` is ever imported,
so the application binds to a throwaway SQLite file and runs with the LLM
disabled - proving the deterministic path works on its own.
"""

from __future__ import annotations

import os
import pathlib
import tempfile

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="learnpath-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
# Blank every provider key so the suite exercises the deterministic path.
os.environ["LLM_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["LOG_LEVEL"] = "WARNING"
# Password hashing is deliberately slow in production. Signing up happens in
# almost every fixture here, so the work factor is dialled right down.
os.environ["AUTH_PBKDF2_ITERATIONS"] = "1000"
