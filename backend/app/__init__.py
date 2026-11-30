"""Load backend/.env and the repo-root .env (KEY=VALUE) if present; real env vars win; empty values are ignored."""
import os as _os
from pathlib import Path as _Path

_here = _Path(__file__).resolve().parent.parent          # backend/
for _env in (_here / ".env", _here.parent / ".env"):     # backend/.env, then repo-root .env
    if _env.exists():
        for _line in _env.read_text().splitlines():
            if "=" in _line and not _line.lstrip().startswith("#"):
                _k, _v = _line.split("=", 1)
                if _v.strip():
                    _os.environ.setdefault(_k.strip(), _v.strip())
