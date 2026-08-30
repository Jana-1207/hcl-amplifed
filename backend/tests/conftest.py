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
