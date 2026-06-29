"""
main.py — SmartRepo AI FastAPI application.

Endpoints:
  GET  /        — health check
  POST /index   — clone & index a repository
  POST /ask     — answer a question about the indexed repo
  POST /error   — explain an error or stack trace
"""

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator

from chains import ask_repository, explain_error
from config import settings
from repository import clone_or_update, collect_files
from vectorstore import index_documents

# ─── Logging setup ────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("smartrepo")


# ─── Startup / shutdown ───────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate config on startup; log a clean message."""
    try:
        settings.validate()
        logger.info("SmartRepo AI backend starting — model=%s", settings.OPENAI_MODEL)
    except ValueError as exc:
        logger.error("Configuration error: %s", exc)
        sys.exit(1)
    yield
    logger.info("SmartRepo AI backend shutting down.")


# ─── App ──────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="SmartRepo AI",
    description="AI-powered repository question answering backend.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Global exception handler ─────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url)
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {str(exc)}"},
    )


# ─── Request / response models ────────────────────────────────────────────────

class IndexRequest(BaseModel):
    repo_url: str

    @field_validator("repo_url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("repo_url cannot be empty.")
        if not v.startswith(("http://", "https://")):
            raise ValueError("repo_url must start with http:// or https://")
        return v


class IndexResponse(BaseModel):
    status: str
    files: int
    chunks: int


class QuestionRequest(BaseModel):
    question: str

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question cannot be empty.")
        return v


class ErrorRequest(BaseModel):
    error: str

    @field_validator("error")
    @classmethod
    def validate_error(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("error cannot be empty.")
        return v


class AnswerResponse(BaseModel):
    answer: str


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.get("/", summary="Health check")
async def health_check():
    """Returns a simple alive signal so the frontend can poll status."""
    return {"message": "SmartRepo AI Backend", "status": "Running"}


@app.post("/index", response_model=IndexResponse, summary="Index a repository")
async def index_repository(body: IndexRequest):
    """
    Clone (or update) the given GitHub repository, extract all source
    files, chunk them, embed them, and store them in ChromaDB.
    """
    logger.info("POST /index — repo_url=%s", body.repo_url)
    try:
        clone_path = clone_or_update(body.repo_url)
    except Exception as exc:
        logger.error("Clone failed: %s", exc)
        raise HTTPException(
            status_code=422,
            detail=f"Failed to clone repository: {str(exc)}. "
                   "Ensure the URL is correct and the repo is publicly accessible.",
        )

    try:
        files = collect_files(clone_path)
    except Exception as exc:
        logger.error("File collection failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to collect files: {str(exc)}",
        )

    if not files:
        raise HTTPException(
            status_code=422,
            detail="No indexable source files found in this repository. "
                   "Check that it contains supported file types (.py, .js, .java, etc.).",
        )

    try:
        file_count, chunk_count = index_documents(files)
    except Exception as exc:
        logger.error("Indexing failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to index documents: {str(exc)}",
        )

    logger.info(
        "POST /index complete — %d files, %d chunks", file_count, chunk_count
    )
    return IndexResponse(
        status="Indexed Successfully",
        files=file_count,
        chunks=chunk_count,
    )


@app.post("/ask", response_model=AnswerResponse, summary="Ask a question")
async def ask_question(body: QuestionRequest):
    """
    Answer a natural-language question about the currently indexed
    repository using retrieval-augmented generation.
    """
    logger.info("POST /ask — question=%r", body.question[:80])
    try:
        answer = ask_repository(body.question)
    except RuntimeError as exc:
        # Not-indexed is a 400 — user needs to index first
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("Q&A chain failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate answer: {str(exc)}",
        )

    return AnswerResponse(answer=answer)


@app.post("/error", response_model=AnswerResponse, summary="Explain an error")
async def explain_error_endpoint(body: ErrorRequest):
    """
    Provide a plain-English explanation and fix suggestions for any
    stack trace or error message. No repository needs to be indexed.
    """
    logger.info("POST /error — error snippet=%r", body.error[:80])
    try:
        answer = explain_error(body.error)
    except Exception as exc:
        logger.error("Error explanation chain failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate explanation: {str(exc)}",
        )

    return AnswerResponse(answer=answer)
