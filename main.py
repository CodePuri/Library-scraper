import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from api.library import router as library_router

app = FastAPI(title="Library Scraper", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(library_router)


@app.get("/")
def index():
    return {
        "service": "library-scraper",
        "status": "ok",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model": os.getenv("LLM_MODEL", "llama-3.3-70b-versatile"),
        "env": os.getenv("APP_ENV", "development"),
    }


@app.on_event("startup")
def startup():
    Path(os.getenv("STORAGE_PATH", "storage/data")).mkdir(parents=True, exist_ok=True)
