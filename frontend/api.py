"""
api.py — All backend communication for SmartRepo AI frontend.
Every function returns a typed dict or raises a descriptive, human-readable
exception — never a raw requests.HTTPError.
"""

import requests
from typing import TypedDict, Optional

BASE_URL = "http://127.0.0.1:8000"
TIMEOUT = 60  # seconds — longer for LLM calls


# ─── Response types ───────────────────────────────────────────────────────────

class HealthResponse(TypedDict):
    message: str
    status: str


class IndexResponse(TypedDict):
    status: str
    files: int
    chunks: int


class AnswerResponse(TypedDict):
    answer: str


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _extract_detail(response: requests.Response) -> str:
    """
    Pull the human-readable 'detail' field out of a FastAPI error body.
    Falls back to the raw response text if the body isn't JSON.
    """
    try:
        body = response.json()
        detail = body.get("detail", "")
        if isinstance(detail, list):
            # Pydantic 422 validation errors are a list of dicts
            return "; ".join(
                e.get("msg", str(e)) for e in detail
            )
        return str(detail) if detail else response.text
    except Exception:
        return response.text or f"HTTP {response.status_code}"


def _handle_response(response: requests.Response) -> dict:
    """
    Convert any non-200 HTTP response into a typed Python exception
    so callers never see a raw requests.HTTPError traceback.
    """
    if response.status_code == 200:
        return response.json()

    detail = _extract_detail(response)

    if response.status_code == 400:
        # FastAPI raises 400 for business-logic errors (e.g. "not indexed yet")
        raise RuntimeError(detail)

    if response.status_code == 422:
        raise ValueError(f"Invalid request: {detail}")

    if response.status_code == 404:
        raise ValueError(
            f"Endpoint not found (404). "
            f"Check the backend is running at {BASE_URL}."
        )

    if response.status_code == 500:
        raise RuntimeError(
            f"Backend server error (500): {detail}\n"
            "Check the backend terminal for the full traceback."
        )

    # Catch-all for any other 4xx / 5xx
    raise RuntimeError(
        f"Backend returned HTTP {response.status_code}: {detail}"
    )


# ─── Public API functions ──────────────────────────────────────────────────────

def health_check() -> Optional[HealthResponse]:
    """
    GET /
    Returns backend health dict or None if unreachable.
    Never raises — used for polling.
    """
    try:
        resp = requests.get(f"{BASE_URL}/", timeout=5)
        if resp.status_code == 200:
            return resp.json()  # type: ignore[return-value]
        return None
    except Exception:
        return None


def index_repository(repo_url: str) -> IndexResponse:
    """
    POST /index
    Clone & index a GitHub repository.
    Returns file and chunk counts on success.
    """
    if not repo_url.strip():
        raise ValueError("Repository URL cannot be empty.")
    if not repo_url.startswith(("http://", "https://")):
        raise ValueError("Repository URL must start with http:// or https://")

    try:
        resp = requests.post(
            f"{BASE_URL}/index",
            json={"repo_url": repo_url.strip()},
            timeout=120,   # cloning large repos can take a while
        )
        return _handle_response(resp)  # type: ignore[return-value]
    except (ValueError, RuntimeError):
        raise
    except requests.ConnectionError:
        raise ConnectionError(
            "Cannot reach the backend. Is it running on port 8000?"
        )
    except requests.Timeout:
        raise TimeoutError(
            "Indexing timed out. Large repos may take longer — try again."
        )


def ask_question(question: str) -> AnswerResponse:
    """
    POST /ask
    Ask a natural-language question about the indexed repository.
    Returns the AI answer.
    """
    if not question.strip():
        raise ValueError("Question cannot be empty.")

    try:
        resp = requests.post(
            f"{BASE_URL}/ask",
            json={"question": question.strip()},
            timeout=TIMEOUT,
        )
        return _handle_response(resp)  # type: ignore[return-value]
    except (ValueError, RuntimeError):
        raise
    except requests.ConnectionError:
        raise ConnectionError(
            "Cannot reach the backend. Is it running on port 8000?"
        )
    except requests.Timeout:
        raise TimeoutError(
            "The request timed out. The LLM may be slow — try again."
        )


def explain_error(error_text: str) -> AnswerResponse:
    """
    POST /error
    Send a stack trace or error message for AI explanation.
    Returns a plain-English explanation.
    """
    if not error_text.strip():
        raise ValueError("Error text cannot be empty.")

    try:
        resp = requests.post(
            f"{BASE_URL}/error",
            json={"error": error_text.strip()},
            timeout=TIMEOUT,
        )
        return _handle_response(resp)  # type: ignore[return-value]
    except (ValueError, RuntimeError):
        raise
    except requests.ConnectionError:
        raise ConnectionError(
            "Cannot reach the backend. Is it running on port 8000?"
        )
    except requests.Timeout:
        raise TimeoutError(
            "The request timed out. The LLM may be slow — try again."
        )
