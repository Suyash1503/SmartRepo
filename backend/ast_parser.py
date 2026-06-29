"""
ast_parser.py — Structural metadata extraction from source files.

For Python files: uses the stdlib `ast` module for 100% accurate results.
For JS/TS/Java/Go/Rust/C#: uses targeted regex patterns.

Output per file (FileNode):
    file_path   : str           — relative path in the repo
    language    : str           — detected language
    classes     : list[str]     — class/struct/interface names
    functions   : list[str]     — function/method names (all levels)
    imports     : list[str]     — imported module/package names

These are stored alongside the vector chunks and queried BEFORE semantic
search when the question mentions a filename, function name, or class name.
"""

import ast
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


# ─── Data model ───────────────────────────────────────────────────────────────

@dataclass
class FileNode:
    file_path: str
    language: str
    classes: list[str] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "language": self.language,
            "classes": self.classes,
            "functions": self.functions,
            "imports": self.imports,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "FileNode":
        return cls(
            file_path=d["file_path"],
            language=d["language"],
            classes=d.get("classes", []),
            functions=d.get("functions", []),
            imports=d.get("imports", []),
        )


# ─── Language detection ───────────────────────────────────────────────────────

_EXT_TO_LANG: dict[str, str] = {
    ".py": "python", ".pyi": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript",
    ".java": "java",
    ".kt": "kotlin", ".kts": "kotlin",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
    ".c": "c", ".cpp": "cpp", ".cc": "cpp", ".h": "c", ".hpp": "cpp",
    ".swift": "swift",
    ".rb": "ruby",
    ".php": "php",
    ".scala": "scala",
    ".vue": "vue", ".svelte": "svelte",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell",
    ".md": "markdown", ".rst": "markdown", ".txt": "text",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml",
    ".toml": "toml", ".xml": "xml",
    ".graphql": "graphql", ".proto": "protobuf",
    ".html": "html", ".css": "css", ".scss": "css", ".sass": "css",
}

_NAME_TO_LANG: dict[str, str] = {
    "Dockerfile": "docker",
    "Makefile": "makefile",
    "docker-compose.yml": "docker",
}


def detect_language(file_path: str) -> str:
    p = Path(file_path)
    if p.name in _NAME_TO_LANG:
        return _NAME_TO_LANG[p.name]
    return _EXT_TO_LANG.get(p.suffix.lower(), "text")


# ─── Python extractor (AST-based) ─────────────────────────────────────────────

def _extract_python(content: str) -> tuple[list[str], list[str], list[str]]:
    """
    Parse Python source with stdlib ast.
    Returns (classes, functions, imports).
    Functions includes both module-level and method names.
    """
    classes: list[str] = []
    functions: list[str] = []
    imports: list[str] = []

    try:
        tree = ast.parse(content)
    except SyntaxError as exc:
        logger.debug("Python AST parse failed: %s", exc)
        return classes, functions, imports

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            classes.append(node.name)

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)

        elif isinstance(node, ast.Import):
            for alias in node.names:
                # top-level package only: "from langchain.core" → "langchain"
                imports.append(alias.name.split(".")[0])

        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module.split(".")[0])

    return (
        _unique(classes),
        _unique(functions),
        _unique(imports),
    )


# ─── JavaScript / TypeScript extractor ────────────────────────────────────────

_JS_CLASS_RE = re.compile(
    r"(?:^|\s)(?:export\s+)?(?:abstract\s+)?class\s+(\w+)", re.MULTILINE
)
_JS_FUNC_RE = re.compile(
    r"""
    (?:
        function\s+(\w+)\s*\(               # function foo(
      | (?:const|let|var)\s+(\w+)\s*=\s*   # const foo =
        (?:async\s*)?\(                     #   (
      | (?:async\s+)?(\w+)\s*\([^)]*\)\s*  # foo(...) {  ← method shorthand
        (?::\s*\w+)?\s*\{
    )
    """,
    re.VERBOSE | re.MULTILINE,
)
_JS_IMPORT_RE = re.compile(
    r"""import\s+.*?from\s+['"]([^'"]+)['"]""", re.MULTILINE
)
_JS_REQUIRE_RE = re.compile(
    r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)"""
)


def _extract_js(content: str) -> tuple[list[str], list[str], list[str]]:
    classes = _JS_CLASS_RE.findall(content)
    raw_funcs = _JS_FUNC_RE.findall(content)
    # Each match is a tuple of 3 groups — take the non-empty one
    functions = [next(g for g in m if g) for m in raw_funcs if any(m)]
    imports_raw = _JS_IMPORT_RE.findall(content) + _JS_REQUIRE_RE.findall(content)
    # Strip relative paths and take the package name
    imports = [
        p.lstrip("./").split("/")[0]
        for p in imports_raw
        if not p.startswith(".")
    ] + [
        p for p in imports_raw
        if p.startswith(".")
    ]
    return _unique(classes), _unique(functions), _unique(imports)


# ─── Java / Kotlin extractor ──────────────────────────────────────────────────

_JAVA_CLASS_RE = re.compile(
    r"(?:public|private|protected|abstract|final|\s)*\s+"
    r"(?:class|interface|enum|record)\s+(\w+)",
    re.MULTILINE,
)
_JAVA_FUNC_RE = re.compile(
    r"(?:public|private|protected|static|final|abstract|synchronized|"
    r"native|strictfp|\s)+[\w<>\[\]]+\s+(\w+)\s*\(",
    re.MULTILINE,
)
_JAVA_IMPORT_RE = re.compile(r"import\s+(?:static\s+)?([\w.]+);")


def _extract_java(content: str) -> tuple[list[str], list[str], list[str]]:
    classes = _JAVA_CLASS_RE.findall(content)
    functions = _JAVA_FUNC_RE.findall(content)
    raw_imports = _JAVA_IMPORT_RE.findall(content)
    # "com.auth0.jwt.JWT" → "jwt"; take the last meaningful segment
    imports = [i.split(".")[-1] for i in raw_imports]
    return _unique(classes), _unique(functions), _unique(imports)


# ─── Go extractor ─────────────────────────────────────────────────────────────

_GO_FUNC_RE = re.compile(r"^func\s+(?:\(\w+\s+\*?\w+\)\s+)?(\w+)\s*\(", re.MULTILINE)
_GO_STRUCT_RE = re.compile(r"^type\s+(\w+)\s+struct", re.MULTILINE)
_GO_IMPORT_RE = re.compile(r'"([\w./]+)"')
_GO_IMPORT_BLOCK_RE = re.compile(r"import\s*\(([^)]+)\)", re.DOTALL)
_GO_SINGLE_IMPORT_RE = re.compile(r'^import\s+"([\w./]+)"', re.MULTILINE)


def _extract_go(content: str) -> tuple[list[str], list[str], list[str]]:
    functions = _GO_FUNC_RE.findall(content)
    classes = _GO_STRUCT_RE.findall(content)  # Go structs ≈ classes
    imports: list[str] = []
    for block in _GO_IMPORT_BLOCK_RE.findall(content):
        imports += [p.split("/")[-1] for p in _GO_IMPORT_RE.findall(block)]
    imports += [p.split("/")[-1] for p in _GO_SINGLE_IMPORT_RE.findall(content)]
    return _unique(classes), _unique(functions), _unique(imports)


# ─── Rust extractor ───────────────────────────────────────────────────────────

_RUST_FN_RE = re.compile(r"(?:pub\s+)?(?:async\s+)?fn\s+(\w+)\s*[<(]", re.MULTILINE)
_RUST_STRUCT_RE = re.compile(r"(?:pub\s+)?struct\s+(\w+)", re.MULTILINE)
_RUST_ENUM_RE = re.compile(r"(?:pub\s+)?enum\s+(\w+)", re.MULTILINE)
_RUST_USE_RE = re.compile(r"^use\s+([\w:]+)", re.MULTILINE)


def _extract_rust(content: str) -> tuple[list[str], list[str], list[str]]:
    functions = _RUST_FN_RE.findall(content)
    classes = _RUST_STRUCT_RE.findall(content) + _RUST_ENUM_RE.findall(content)
    imports = [u.split("::")[0] for u in _RUST_USE_RE.findall(content)]
    return _unique(classes), _unique(functions), _unique(imports)


# ─── C# extractor ─────────────────────────────────────────────────────────────

_CS_CLASS_RE = re.compile(
    r"(?:public|private|protected|internal|abstract|sealed|\s)*\s+"
    r"(?:class|interface|struct|enum|record)\s+(\w+)",
    re.MULTILINE,
)
_CS_FUNC_RE = re.compile(
    r"(?:public|private|protected|internal|static|virtual|override|"
    r"abstract|async|\s)+[\w<>\[\]?]+\s+(\w+)\s*\(",
    re.MULTILINE,
)
_CS_USING_RE = re.compile(r"^using\s+(?:static\s+)?([\w.]+);", re.MULTILINE)


def _extract_csharp(content: str) -> tuple[list[str], list[str], list[str]]:
    classes = _CS_CLASS_RE.findall(content)
    functions = _CS_FUNC_RE.findall(content)
    imports = [u.split(".")[-1] for u in _CS_USING_RE.findall(content)]
    return _unique(classes), _unique(functions), _unique(imports)


# ─── Generic regex fallback ───────────────────────────────────────────────────

_GEN_CLASS_RE = re.compile(
    r"(?:class|interface|struct|trait|abstract)\s+(\w+)", re.MULTILINE
)
_GEN_FUNC_RE = re.compile(
    r"(?:def|func|function|fn|fun|sub|procedure)\s+(\w+)\s*[(<]", re.MULTILINE
)
_GEN_IMPORT_RE = re.compile(
    r"(?:import|require|use|include|from)\s+['\"]?([\w./\\-]+)['\"]?", re.MULTILINE
)


def _extract_generic(content: str) -> tuple[list[str], list[str], list[str]]:
    classes = _GEN_CLASS_RE.findall(content)
    functions = _GEN_FUNC_RE.findall(content)
    raw = _GEN_IMPORT_RE.findall(content)
    imports = [r.split("/")[-1].split("\\")[-1].rstrip("'\"") for r in raw]
    return _unique(classes), _unique(functions), _unique(imports)


# ─── Dispatcher ───────────────────────────────────────────────────────────────

_EXTRACTORS = {
    "python":     _extract_python,
    "javascript": _extract_js,
    "typescript": _extract_js,
    "vue":        _extract_js,
    "svelte":     _extract_js,
    "java":       _extract_java,
    "kotlin":     _extract_java,
    "scala":      _extract_java,
    "go":         _extract_go,
    "rust":       _extract_rust,
    "csharp":     _extract_csharp,
}


def extract_file_node(file_path: str, content: str) -> FileNode:
    """
    Parse a single source file and return a FileNode with structural metadata.
    Never raises — returns an empty FileNode on any parse failure.
    """
    lang = detect_language(file_path)
    extractor = _EXTRACTORS.get(lang, _extract_generic)

    try:
        classes, functions, imports = extractor(content)
    except Exception as exc:
        logger.warning("Metadata extraction failed for %s: %s", file_path, exc)
        classes, functions, imports = [], [], []

    node = FileNode(
        file_path=file_path,
        language=lang,
        classes=classes,
        functions=functions,
        imports=imports,
    )
    logger.debug(
        "FileNode %s → lang=%s classes=%s funcs=%s imports=%s",
        file_path, lang, classes[:3], functions[:5], imports[:5],
    )
    return node


def extract_all_file_nodes(files: list[dict]) -> list[FileNode]:
    """
    Process a list of {"path": str, "content": str} dicts and return
    one FileNode per file.
    """
    nodes = []
    for f in files:
        node = extract_file_node(f["path"], f["content"])
        nodes.append(node)
    logger.info("Extracted metadata from %d files.", len(nodes))
    return nodes


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _unique(lst: list[str]) -> list[str]:
    """Deduplicate while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in lst:
        item = item.strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out
