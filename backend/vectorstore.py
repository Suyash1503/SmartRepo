"""
vectorstore.py — Semantic chunking, embedding, and ChromaDB persistence.

Changes from v1:
  - Semantic-aware chunking: tries to keep classes, functions, and logical
    blocks intact before falling back to character-count splitting.
  - Extracts FileNode metadata via ast_parser and feeds hybrid_retriever.
  - Builds a file_path → [Document] index so metadata lookup can retrieve
    all chunks belonging to a specific file instantly.
  - Wipes stale ChromaDB data on re-index so embedding mismatches can't persist.
"""

import logging
import re
import shutil
from pathlib import Path

from langchain_chroma import Chroma
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ast_parser import extract_all_file_nodes
from config import settings
from hybrid_retriever import set_file_index

logger = logging.getLogger(__name__)

# ── Singletons ────────────────────────────────────────────────────────────────
_embeddings: HuggingFaceEmbeddings | None = None
_vectorstore: Chroma | None = None
_COLLECTION = "smartrepo"


def _get_embeddings() -> HuggingFaceEmbeddings:
    global _embeddings
    if _embeddings is None:
        model_name = settings.OPENAI_EMBEDDING_MODEL
        logger.info("Loading embedding model: %s", model_name)
        _embeddings = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        logger.info("Embedding model ready.")
    return _embeddings


# ─── Semantic-aware chunking ──────────────────────────────────────────────────

# Python block boundary: class or top-level def
_PY_BLOCK_RE = re.compile(r"^(?:class |def |async def )", re.MULTILINE)

# JS/TS block boundary: class, function, const/let/var = () =>
_JS_BLOCK_RE = re.compile(
    r"^(?:(?:export\s+)?(?:default\s+)?class\s|"
    r"(?:export\s+)?(?:async\s+)?function\s|"
    r"(?:const|let|var)\s+\w+\s*=\s*(?:async\s*)?\()",
    re.MULTILINE,
)

# Java/C#/Go: method/class declarations
_JAVA_BLOCK_RE = re.compile(
    r"^(?:\s*(?:public|private|protected|static|final|abstract|"
    r"override|async)\s+)+[\w<>\[\]]+\s+\w+\s*\(",
    re.MULTILINE,
)


def _semantic_split(file_path: str, content: str) -> list[str]:
    """
    Split source content into semantic chunks:
      1. Try to split at class/function boundaries for known languages.
      2. If blocks are still too large, sub-split with RecursiveCharacterTextSplitter.
      3. Fall back to pure RecursiveCharacterTextSplitter for unknown languages.

    Goal: never split a function definition in half.
    """
    ext = Path(file_path).suffix.lower()
    max_size = settings.CHUNK_SIZE
    overlap = settings.CHUNK_OVERLAP

    # Choose boundary pattern
    if ext in {".py", ".pyi"}:
        boundary_re = _PY_BLOCK_RE
    elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue"}:
        boundary_re = _JS_BLOCK_RE
    elif ext in {".java", ".kt", ".cs", ".go", ".scala"}:
        boundary_re = _JAVA_BLOCK_RE
    else:
        boundary_re = None

    if boundary_re:
        blocks = _split_by_boundary(content, boundary_re)
    else:
        blocks = [content]

    # Sub-split any block that's still too large
    fallback = RecursiveCharacterTextSplitter(
        chunk_size=max_size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", " ", ""],
    )

    final_chunks: list[str] = []
    for block in blocks:
        if len(block) <= max_size:
            if block.strip():
                final_chunks.append(block)
        else:
            sub = fallback.split_text(block)
            final_chunks.extend(s for s in sub if s.strip())

    return final_chunks if final_chunks else [content]


def _split_by_boundary(content: str, boundary_re: re.Pattern) -> list[str]:
    """
    Split content at every match of boundary_re.
    Returns a list of blocks, each starting at a boundary.
    Any content before the first boundary is kept as its own block.
    """
    matches = list(boundary_re.finditer(content))
    if not matches:
        return [content]

    blocks: list[str] = []
    # Content before first boundary (imports, module docstring, etc.)
    preamble = content[: matches[0].start()].strip()
    if preamble:
        blocks.append(preamble)

    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        block = content[start:end].strip()
        if block:
            blocks.append(block)

    return blocks


# ─── Document builder ─────────────────────────────────────────────────────────

def _files_to_documents(files: list[dict]) -> tuple[list[Document], dict[str, list[Document]]]:
    """
    Convert file dicts → semantically chunked LangChain Documents.
    Returns:
        (all_documents, chunks_by_file)
        chunks_by_file maps file_path → its Document list for metadata lookup.
    """
    all_docs: list[Document] = []
    chunks_by_file: dict[str, list[Document]] = {}

    for file in files:
        file_path: str = file["path"]
        content: str = file["content"]
        ext = Path(file_path).suffix or Path(file_path).name

        chunks = _semantic_split(file_path, content)
        file_docs: list[Document] = []

        for i, chunk in enumerate(chunks):
            doc = Document(
                page_content=chunk,
                metadata={
                    "source": file_path,
                    "extension": ext,
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                },
            )
            file_docs.append(doc)
            all_docs.append(doc)

        chunks_by_file[file_path] = file_docs

    logger.info(
        "Semantic chunking: %d files → %d chunks.", len(files), len(all_docs)
    )
    return all_docs, chunks_by_file


# ─── Indexing ─────────────────────────────────────────────────────────────────

def index_documents(files: list[dict]) -> tuple[int, int]:
    """
    Full indexing pipeline:
      1. Extract AST metadata into FileNodes
      2. Semantic chunking → Documents
      3. Embed + persist to ChromaDB
      4. Feed metadata index into hybrid_retriever

    Returns: (file_count, chunk_count)
    """
    global _vectorstore

    if not files:
        raise ValueError("No indexable files found in the repository.")

    # Step 1 — AST metadata extraction
    logger.info("Step 1/4 — Extracting AST metadata...")
    file_nodes = extract_all_file_nodes(files)

    # Step 2 — Semantic chunking
    logger.info("Step 2/4 — Semantic chunking...")
    documents, chunks_by_file = _files_to_documents(files)

    # Step 3 — Embed + persist to ChromaDB
    logger.info("Step 3/4 — Embedding and persisting to ChromaDB...")
    embeddings = _get_embeddings()
    chroma_path = Path(settings.CHROMA_DIR)

    if chroma_path.exists():
        shutil.rmtree(chroma_path)
        logger.info("Wiped stale chroma_db at %s", chroma_path)
    chroma_path.mkdir(parents=True, exist_ok=True)

    _vectorstore = Chroma.from_documents(
        documents=documents,
        embedding=embeddings,
        persist_directory=str(chroma_path),
        collection_name=_COLLECTION,
    )

    count = _vectorstore._collection.count()
    if count == 0:
        _vectorstore = None
        raise RuntimeError(
            "ChromaDB has 0 chunks after indexing. "
            "Ensure sentence-transformers is installed: pip install sentence-transformers"
        )
    logger.info("ChromaDB: %d chunks persisted.", count)

    # Step 4 — populate hybrid retriever metadata index
    logger.info("Step 4/4 — Loading metadata index into hybrid retriever...")
    set_file_index(file_nodes, chunks_by_file)

    logger.info(
        "Indexing complete — %d files, %d chunks.", len(files), len(documents)
    )
    return len(files), len(documents)


# ─── Retrieval ────────────────────────────────────────────────────────────────

def get_retriever():
    """
    Return a LangChain retriever backed by ChromaDB.
    Loads from disk on first call after a server restart.
    Raises RuntimeError if nothing has been indexed yet.
    """
    global _vectorstore

    if _vectorstore is None:
        chroma_path = Path(settings.CHROMA_DIR)
        if not chroma_path.exists():
            raise RuntimeError(
                "No repository indexed yet. "
                "Use the sidebar to index a repository first."
            )
        logger.info("Loading ChromaDB from disk: %s", chroma_path)
        try:
            store = Chroma(
                persist_directory=str(chroma_path),
                embedding_function=_get_embeddings(),
                collection_name=_COLLECTION,
            )
            count = store._collection.count()
            if count == 0:
                raise RuntimeError(
                    "No repository indexed yet. "
                    "Use the sidebar to index a repository first."
                )
            _vectorstore = store
            logger.info("Loaded ChromaDB — %d chunks.", count)
        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError(
                "No repository indexed yet. "
                "Use the sidebar to index a repository first."
            ) from exc

    return _vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": settings.RETRIEVAL_K},
    )
