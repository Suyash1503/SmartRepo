"""
hybrid_retriever.py — Hybrid RAG retrieval engine for SmartRepo AI.

Retrieval order:
  1. METADATA LOOKUP  — deterministic search over FileNode index
     Detects filenames, function names, class names, and imports in the
     question and returns all chunks belonging to matching files.

  2. VECTOR SEARCH    — semantic similarity via ChromaDB / pgvector
     Retrieves top-K chunks by cosine similarity regardless of metadata.

  3. MERGE + DEDUPLICATE
     Metadata matches appear first (highest priority), then unique
     semantic matches. Chunks from the same file+index are deduplicated.

  4. RICH CONTEXT FORMATTING
     Every chunk is rendered as:
         File: backend/main.py
         Language: python
         ---
         <code>

Debug logs at every stage show what was matched and why.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document

from ast_parser import FileNode

logger = logging.getLogger(__name__)


# ─── In-memory index ──────────────────────────────────────────────────────────
# Populated by vectorstore.index_documents() and shared here via module state.

_file_nodes: list[FileNode] = []
_file_chunks: dict[str, list[Document]] = {}   # file_path → its chunks


def set_file_index(nodes: list[FileNode], chunks_by_file: dict[str, list[Document]]) -> None:
    """Called once after indexing to populate the metadata index."""
    global _file_nodes, _file_chunks
    _file_nodes = nodes
    _file_chunks = chunks_by_file
    logger.info(
        "Hybrid retriever index loaded — %d file nodes, %d files with chunks.",
        len(_file_nodes), len(_file_chunks),
    )


def get_file_nodes() -> list[FileNode]:
    return _file_nodes


# ─── Intent detection ─────────────────────────────────────────────────────────

@dataclass
class QueryIntent:
    filenames: list[str]       # e.g. ["main.py", "auth.py"]
    functions: list[str]       # e.g. ["index_repository", "login"]
    classes: list[str]         # e.g. ["UserService", "RepositoryIndexer"]
    imports: list[str]         # e.g. ["jwt", "sqlalchemy"]
    is_structural: bool        # True when any of the above was detected


# Common stop words that look like identifiers but aren't
_STOP_WORDS = frozenset({
    "the", "this", "that", "what", "where", "which", "when", "how",
    "does", "do", "is", "are", "was", "were", "has", "have",
    "and", "or", "in", "on", "at", "to", "of", "for", "with",
    "main", "test", "file", "code", "class", "function", "method",
    "module", "package", "library", "import", "define", "use",
    "explain", "describe", "show", "tell", "find", "locate",
    "repository", "repo", "project", "codebase",
})

# Matches filenames: something.py / something.js / auth_service.ts etc.
_FILENAME_RE = re.compile(
    r"\b([\w\-]+\.(?:py|js|jsx|ts|tsx|java|kt|go|rs|cs|cpp|c|h|"
    r"rb|php|swift|vue|svelte|scala|md|sh|yaml|yml|json|toml|html|css))\b",
    re.IGNORECASE,
)

# Matches snake_case or camelCase identifiers that look like function/class names
_IDENTIFIER_RE = re.compile(r"\b([a-z_][a-z0-9_]{2,}|[A-Z][a-zA-Z0-9]{2,})\b")


def detect_intent(question: str) -> QueryIntent:
    """
    Analyse the question to detect explicit structural references.

    Examples:
        "Explain main.py"              → filenames=["main.py"]
        "What does index_repository do?" → functions=["index_repository"]
        "Where is JWT used?"           → imports=["jwt"]
        "Explain RepositoryIndexer"    → classes=["RepositoryIndexer"]
    """
    # ── Filenames ────────────────────────────────────────────────────────────
    filenames = [m.lower() for m in _FILENAME_RE.findall(question)]

    # ── Build lookup sets from index ──────────────────────────────────────────
    all_functions: set[str] = set()
    all_classes: set[str] = set()
    all_imports: set[str] = set()

    for node in _file_nodes:
        all_functions.update(f.lower() for f in node.functions)
        all_classes.update(c.lower() for c in node.classes)
        all_imports.update(i.lower() for i in node.imports)

    # ── Candidate identifiers from question ───────────────────────────────────
    candidates = [
        m for m in _IDENTIFIER_RE.findall(question)
        if m.lower() not in _STOP_WORDS and len(m) > 2
    ]

    matched_functions: list[str] = []
    matched_classes: list[str] = []
    matched_imports: list[str] = []

    for candidate in candidates:
        cl = candidate.lower()
        if cl in all_functions:
            matched_functions.append(cl)
        if cl in all_classes:
            matched_classes.append(cl)
        if cl in all_imports:
            matched_imports.append(cl)

    # Also check for import/library names literally mentioned
    # e.g. "Where is SentenceTransformer used?" → check imports too
    words = re.findall(r"\b\w+\b", question.lower())
    for word in words:
        if word in all_imports and word not in matched_imports:
            matched_imports.append(word)

    is_structural = bool(
        filenames or matched_functions or matched_classes or matched_imports
    )

    intent = QueryIntent(
        filenames=filenames,
        functions=matched_functions,
        classes=matched_classes,
        imports=matched_imports,
        is_structural=is_structural,
    )

    logger.info(
        "Query intent — filenames=%s functions=%s classes=%s imports=%s structural=%s",
        intent.filenames, intent.functions, intent.classes,
        intent.imports, intent.is_structural,
    )
    return intent


# ─── Metadata lookup ──────────────────────────────────────────────────────────

def _metadata_lookup(intent: QueryIntent) -> list[Document]:
    """
    Deterministic lookup: find all files whose metadata matches the intent,
    then return all their chunks. Priority order:
      1. filename match (most specific)
      2. class name match
      3. function name match
      4. import/library match
    """
    matched_paths: list[str] = []  # ordered, deduplicated

    def _add(path: str) -> None:
        if path not in matched_paths:
            matched_paths.append(path)

    # 1. Filename matches — check if the basename matches
    for node in _file_nodes:
        basename = Path(node.file_path).name.lower()
        stem = Path(node.file_path).stem.lower()
        for fname in intent.filenames:
            fname_stem = Path(fname).stem.lower()
            if basename == fname.lower() or stem == fname_stem:
                _add(node.file_path)
                logger.info("  Filename match: %s → %s", fname, node.file_path)

    # 2. Class name matches
    for node in _file_nodes:
        for cls in intent.classes:
            if cls in [c.lower() for c in node.classes]:
                _add(node.file_path)
                logger.info("  Class match: %s → %s", cls, node.file_path)

    # 3. Function name matches
    for node in _file_nodes:
        for fn in intent.functions:
            if fn in [f.lower() for f in node.functions]:
                _add(node.file_path)
                logger.info("  Function match: %s → %s", fn, node.file_path)

    # 4. Import matches
    for node in _file_nodes:
        for imp in intent.imports:
            if imp in [i.lower() for i in node.imports]:
                _add(node.file_path)
                logger.info("  Import match: %s → %s", imp, node.file_path)

    if not matched_paths:
        logger.info("  No metadata matches found.")
        return []

    # Collect all chunks for matched files, in priority order
    docs: list[Document] = []
    for path in matched_paths:
        chunks = _file_chunks.get(path, [])
        docs.extend(chunks)
        logger.info("  Retrieved %d chunks for %s", len(chunks), path)

    logger.info("Metadata lookup total: %d chunks from %d files.", len(docs), len(matched_paths))
    return docs


# ─── Deduplication ────────────────────────────────────────────────────────────

def _dedup_key(doc: Document) -> str:
    """Unique key for a chunk: source path + chunk index."""
    src = doc.metadata.get("source", "")
    idx = doc.metadata.get("chunk_index", doc.page_content[:40])
    return f"{src}::{idx}"


def _merge(meta_docs: list[Document], vector_docs: list[Document]) -> list[Document]:
    """
    Merge metadata and vector results.
    Metadata matches come first; vector matches fill in unique additions.
    Deduplicates by (source, chunk_index).
    """
    seen: set[str] = set()
    merged: list[Document] = []

    for doc in meta_docs:
        key = _dedup_key(doc)
        if key not in seen:
            seen.add(key)
            merged.append(doc)

    for doc in vector_docs:
        key = _dedup_key(doc)
        if key not in seen:
            seen.add(key)
            merged.append(doc)

    logger.info(
        "Merged context: %d meta + %d vector → %d unique chunks.",
        len(meta_docs), len(vector_docs), len(merged),
    )
    return merged


# ─── Public retrieval entry point ─────────────────────────────────────────────

def hybrid_retrieve(question: str, vector_retriever) -> list[Document]:
    """
    Full hybrid retrieval pipeline.

    Args:
        question:         The user's natural-language question.
        vector_retriever: A LangChain retriever (from vectorstore.get_retriever()).

    Returns:
        Ordered, deduplicated list of Document chunks — metadata matches first.
    """
    logger.info("=== Hybrid Retrieve: %r ===", question[:80])
    logger.info("Repository indexed: %d files", len(_file_nodes))

    # Step 1 — detect structural intent
    intent = detect_intent(question)

    # Step 2 — metadata lookup (fast, deterministic)
    meta_docs = _metadata_lookup(intent) if intent.is_structural else []

    # Step 3 — vector similarity search (always run)
    logger.info("Running vector search...")
    try:
        vector_docs = vector_retriever.invoke(question)
        logger.info("Vector search returned %d chunks.", len(vector_docs))
    except Exception as exc:
        logger.warning("Vector search failed: %s", exc)
        vector_docs = []

    # Step 4 — merge and deduplicate
    merged = _merge(meta_docs, vector_docs)

    if not merged:
        logger.warning("No chunks retrieved — returning empty context.")
    else:
        sources = list({d.metadata.get("source", "?") for d in merged})
        logger.info("Final context sources: %s", sources)

    return merged


# ─── Context formatter ────────────────────────────────────────────────────────

def format_context(docs: list[Document]) -> str:
    """
    Render retrieved chunks for the LLM prompt.

    Each chunk is formatted as:
        File: backend/main.py
        Language: python
        ---
        <code content>

    Chunks are grouped by file so the LLM gets a coherent view.
    """
    if not docs:
        return (
            "No relevant source code was found in the indexed repository "
            "for this query."
        )

    # Group chunks by source file (preserving order of first appearance)
    file_order: list[str] = []
    by_file: dict[str, list[Document]] = {}
    for doc in docs:
        src = doc.metadata.get("source", "unknown")
        if src not in by_file:
            file_order.append(src)
            by_file[src] = []
        by_file[src].append(doc)

    parts: list[str] = []
    for src in file_order:
        file_docs = sorted(
            by_file[src],
            key=lambda d: d.metadata.get("chunk_index", 0),
        )
        # Find the language from the node index (fallback to extension)
        lang = "unknown"
        for node in _file_nodes:
            if node.file_path == src:
                lang = node.language
                break

        combined = "\n\n".join(d.page_content for d in file_docs)
        parts.append(
            f"File: {src}\n"
            f"Language: {lang}\n"
            f"{'─' * 60}\n"
            f"{combined}"
        )

    return "\n\n{'═' * 60}\n\n".join(parts)
