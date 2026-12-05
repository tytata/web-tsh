from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from webapp.app import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env.local")

app = create_app(
    {
        "STORAGE_ROOT": os.environ.get(
            "STORAGE_ROOT", str(PROJECT_ROOT / "local-data")
        ),
        "SESSION_COOKIE_SECURE": False,
        "TRUST_PROXY": False,
    }
)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
