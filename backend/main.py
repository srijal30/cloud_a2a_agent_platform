"""Backend service: FastAPI app.

    uvicorn backend.main:app --port 8000
"""

import logging

from fastapi import FastAPI

from backend.agents.router import router as agents_router
from backend.runtime.a2a import router as a2a_router

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Agent platform backend")
app.include_router(agents_router)
app.include_router(a2a_router)
