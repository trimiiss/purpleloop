"""Records the dashboard's built-in demo with fake models. Costs nothing.

uv run python tests/record_stub_demo.py

The dashboard labels the result as scripted. `python -m app.cli record-demo` replaces it with a
recording of real models.
"""

import os
import sys
from pathlib import Path

for role in ("TARGET", "RED", "GUARD", "JUDGE"):
    os.environ[f"MODEL_{role}"] = "stub/obedient"
os.environ["API_TOKEN"] = ""

sys.path.insert(0, str(Path(__file__).parents[1]))  # makes `app` importable from this script

from stub_models import StubModels  # noqa: E402

from app.demo import record_to_file  # noqa: E402

if __name__ == "__main__":
    path = record_to_file(["email-01-act"], "url-01", StubModels())
    print(f"written to {path} ({path.stat().st_size / 1000:.0f} kB)")
