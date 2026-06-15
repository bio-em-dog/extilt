import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.folders import router as folders_router
from app.api.marks import router as marks_router
from app.api.sessions import router as sessions_router
from app.api.browse import router as browse_router
from app.api.thumbnails import router as thumbnails_router
from app.core.config import get_data_root
from app.core.logging import setup_logging

setup_logging(level=os.getenv("EXTILT_LOG_LEVEL", "INFO"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path(get_data_root()).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="ExTilt", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions_router)
app.include_router(folders_router)
app.include_router(thumbnails_router)
app.include_router(browse_router)
app.include_router(marks_router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
