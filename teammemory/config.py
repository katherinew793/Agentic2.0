"""Settings that must be in place before cognee is imported.

Import this module first, then cognee:

    from teammemory import config  # noqa: F401
    import cognee
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STORE = PROJECT_ROOT / ".cognee_data"

# Keep cognee's databases in the project (gitignored), not inside .venv,
# so recreating the virtual environment doesn't wipe the team's memory.
os.environ.setdefault("SYSTEM_ROOT_DIRECTORY", str(STORE / "system"))
os.environ.setdefault("DATA_ROOT_DIRECTORY", str(STORE / "data"))
os.environ.setdefault("CACHE_ROOT_DIRECTORY", str(STORE / "cache"))

# Single-user local app for now: turn off cognee's multi-user access control,
# so every dataset lives in one shared store that recall searches as a whole.
os.environ.setdefault("ENABLE_BACKEND_ACCESS_CONTROL", "false")

# Don't send cognee's usage telemetry off this machine.
os.environ.setdefault("TELEMETRY_DISABLED", "1")
