"""
config.py — Centralised settings loaded from .env / environment variables.
All other modules import from here — no os.getenv calls scattered around.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the backend directory (parent of this file's directory)
_HERE = Path(__file__).parent
load_dotenv(_HERE / ".env")


class Settings:
    """Typed, validated application settings."""

    # ── LLM provider ──────────────────────────────────────────────────────────
    # Set OPENAI_API_BASE to https://openrouter.ai/api/v1 when using OpenRouter.
    # Leave blank (or set to the OpenAI default) for standard OpenAI usage.
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_API_BASE: str = os.getenv(
        "OPENAI_API_BASE", "https://openrouter.ai/api/v1"
    )
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "meta-llama/llama-3-8b-instruct:free")
    OPENAI_EMBEDDING_MODEL: str = os.getenv("OPENAI_EMBEDDING_MODEL", "all-MiniLM-L6-v2")

    # ── Chunking ──────────────────────────────────────────────────────────────
    CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "1000"))
    CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "150"))

    # ── Retrieval ─────────────────────────────────────────────────────────────
    RETRIEVAL_K: int = int(os.getenv("RETRIEVAL_K", "6"))

    # ── Storage paths ─────────────────────────────────────────────────────────
    CLONE_DIR: Path = Path(os.getenv("CLONE_DIR", str(_HERE / "repos")))
    CHROMA_DIR: Path = Path(os.getenv("CHROMA_DIR", str(_HERE / "chroma_db")))

    # ── File extensions to index ───────────────────────────────────────────────
    SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
        {
            # Python
            ".py", ".pyi",
            # JavaScript / TypeScript
            ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
            # Java / Kotlin / Scala
            ".java", ".kt", ".kts", ".scala",
            # C / C++ / C#
            ".c", ".cpp", ".cc", ".h", ".hpp", ".cs",
            # Go / Rust / Swift
            ".go", ".rs", ".swift",
            # Web
            ".html", ".css", ".scss", ".sass", ".vue", ".svelte",
            # Data / Config
            ".json", ".yaml", ".yml", ".toml", ".env.example",
            ".xml", ".graphql", ".proto",
            # Shell
            ".sh", ".bash", ".zsh", ".fish",
            # Docs
            ".md", ".rst", ".txt",
            # Build / infra
            "Dockerfile", ".dockerfile", "Makefile",
        }
    )

    # ── Files / dirs to skip during indexing ──────────────────────────────────
    SKIP_DIRS: frozenset[str] = frozenset(
        {
            ".git", "__pycache__", "node_modules", ".venv", "venv", "env",
            "dist", "build", ".next", ".nuxt", "target", "out", "coverage",
            ".mypy_cache", ".pytest_cache", ".tox", "eggs", ".eggs",
        }
    )

    def validate(self) -> None:
        """Raise ValueError on missing required settings."""
        if not self.OPENAI_API_KEY:
            raise ValueError(
                "OPENAI_API_KEY is not set. "
                "Add it to your .env file or environment variables."
            )
        self.CLONE_DIR.mkdir(parents=True, exist_ok=True)
        self.CHROMA_DIR.mkdir(parents=True, exist_ok=True)


settings = Settings()
