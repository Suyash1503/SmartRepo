# SmartRepo AI — Backend

FastAPI + LangChain + ChromaDB backend that powers the SmartRepo AI frontend.

## Architecture

```
backend/
├── main.py          # FastAPI app, all routes
├── config.py        # Settings loaded from .env
├── repository.py    # Git clone + file discovery
├── vectorstore.py   # ChromaDB indexing & retrieval
├── chains.py        # LangChain LCEL chains (Q&A + error explain)
├── requirements.txt
└── .env.example     # Copy to .env and fill in your API key
```

## Quick start

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env and set OPENAI_API_KEY=sk-...

# 4. Start the server
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at **http://127.0.0.1:8000**.  
Interactive docs: **http://127.0.0.1:8000/docs**

## API reference

| Method | Path      | Description                              |
|--------|-----------|------------------------------------------|
| GET    | `/`       | Health check                             |
| POST   | `/index`  | Clone & index a GitHub repository        |
| POST   | `/ask`    | Ask a question about the indexed repo    |
| POST   | `/error`  | Explain any error / stack trace          |

### POST /index
```json
{ "repo_url": "https://github.com/user/repo.git" }
```
Response:
```json
{ "status": "Indexed Successfully", "files": 52, "chunks": 260 }
```

### POST /ask
```json
{ "question": "Where is JWT authentication implemented?" }
```
Response:
```json
{ "answer": "JWT authentication is implemented in..." }
```

### POST /error
```json
{ "error": "ModuleNotFoundError: No module named 'fastapi'" }
```
Response:
```json
{ "answer": "This error means..." }
```

## Environment variables

| Variable               | Default                    | Description                        |
|------------------------|----------------------------|------------------------------------|
| `OPENAI_API_KEY`       | *(required)*               | Your OpenAI API key                |
| `OPENAI_MODEL`         | `gpt-4o-mini`              | Chat completion model              |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model                    |
| `CHUNK_SIZE`           | `1000`                     | Token chunk size for splitting     |
| `CHUNK_OVERLAP`        | `150`                      | Overlap between chunks             |
| `RETRIEVAL_K`          | `6`                        | Top-k chunks retrieved per query   |
| `CLONE_DIR`            | `./repos`                  | Where repos are cloned             |
| `CHROMA_DIR`           | `./chroma_db`              | Where ChromaDB persists data       |

## Notes

- Only **public** repositories can be indexed without additional auth.
- Re-indexing a repo wipes the previous ChromaDB collection — each `POST /index` call starts fresh.
- The error explanation endpoint (`POST /error`) works without any indexed repository.
