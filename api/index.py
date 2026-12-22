from __future__ import annotations

import sys
from pathlib import Path

# Ensure sibling backend/ modules (main, database, models, schemas, financial_engine, ai_analyst)
# are importable from the Vercel Python serverless entrypoint.
BACKEND_DIR = str(Path(__file__).resolve().parent.parent / "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

try:
    from main import app  # noqa: E402, F401
except Exception as exc:
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    app = FastAPI()
    _err_type = type(exc).__name__
    _err_msg = str(exc)

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    async def _startup_error(path: str):
        return JSONResponse(
            status_code=500,
            content={
                "detail": f"Startup failed: {_err_type}: {_err_msg}",
                "error_type": _err_type,
                "message": _err_msg,
            },
        )
