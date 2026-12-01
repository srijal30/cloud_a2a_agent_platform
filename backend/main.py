"""Backend service: FastAPI app.

    uvicorn backend.main:app --port 8000
"""

import logging

from fastapi import FastAPI

from backend import config, errors
from backend.agents.router import router as agents_router
from backend.runtime.a2a import router as a2a_router
from backend.runtime.router import router as runtime_router
from backend.users.router import router as users_router

logging.basicConfig(level=logging.INFO)

if len(config.JWT_SECRET) < 32:
    raise SystemExit("JWT_SECRET must be set to a random string of at least 32 characters")

app = FastAPI(title="Agent platform backend")
errors.install(app)
app.include_router(users_router)
app.include_router(agents_router)
app.include_router(runtime_router)
app.include_router(a2a_router)
