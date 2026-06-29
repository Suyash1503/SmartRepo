"""
chains.py — Hybrid RAG chains for SmartRepo AI.

Bug fixed in this version:
───────────────────────────
Groq (and some OpenRouter-hosted Llama models with Llama Guard enabled)
prepend safety metadata directly into choices[0].message.content:

    "User Safety: safe\n\nActual answer here..."

This caused the frontend to display "User Safety: safe" instead of the
real answer. The fix is in OpenRouterLLM._generate():

  1. Print the raw API response for debugging (Step 1 per spec).
  2. Extract choices[0].message.content (Step 2).
  3. Strip all safety-metadata prefixes with a regex (Step 5).
  4. If only metadata was returned (model refused), raise a clear error.
  5. Log the cleaned content before returning (Step 6).

FastAPI /ask returns {"answer": "<cleaned text>"} — nothing else (Step 3).
The Streamlit frontend reads response.json()["answer"] — unchanged (Step 4).
"""

import logging
import re
from typing import Any, List, Optional

import httpx
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from config import settings
from hybrid_retriever import hybrid_retrieve, format_context
from vectorstore import get_retriever

logger = logging.getLogger(__name__)


# ─── Safety metadata stripping ────────────────────────────────────────────────
#
# Groq / Llama Guard inserts lines like these at the START of content:
#   "User Safety: safe"
#   "Assistant Safety: safe"
#   "Input Safety: safe"
#   "Output Safety: safe"
#   "safe"   (bare line)
#
# We strip all of them before returning the content to the caller.

_SAFETY_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:User\s+Safety\s*:\s*\S+\s*\n?)"        # User Safety: safe
    r"|(?:Assistant\s+Safety\s*:\s*\S+\s*\n?)"   # Assistant Safety: safe
    r"|(?:Input\s+Safety\s*:\s*\S+\s*\n?)"       # Input Safety: safe
    r"|(?:Output\s+Safety\s*:\s*\S+\s*\n?)"      # Output Safety: safe
    r"|(?:safe\s*\n)"                              # bare "safe" line
    r"|(?:unsafe\s*\n)"                            # bare "unsafe" line
    r")+",
    re.IGNORECASE | re.MULTILINE,
)

# Matches content that is ONLY safety tokens with no real answer
_ONLY_SAFETY_RE = re.compile(
    r"^(?:(?:User|Assistant|Input|Output)\s+Safety\s*:\s*\S+\s*\n?\s*)+$",
    re.IGNORECASE | re.MULTILINE,
)


def _clean_llm_content(raw: str) -> str:
    """
    Remove Groq/Llama Guard safety-metadata prefixes from LLM content.

    Steps:
      1. Strip known safety prefix patterns from the start of the string.
      2. If stripping left us with nothing (model only returned metadata),
         raise RuntimeError so the frontend sees a clear message.
      3. Return the cleaned content.
    """
    logger.debug("Raw LLM content (first 200 chars): %r", raw[:200])

    cleaned = _SAFETY_PREFIX_RE.sub("", raw).strip()

    if not cleaned or _ONLY_SAFETY_RE.match(cleaned):
        logger.warning(
            "LLM returned only safety metadata — no real answer. "
            "Raw content: %r", raw[:300]
        )
        raise RuntimeError(
            "The language model returned only a safety-check result and no answer. "
            "This usually means the model (or provider) flagged the query. "
            "Try rephrasing your question, or switch to a different model in .env "
            "(e.g. OPENAI_MODEL=openrouter/free or a non-Llama-Guard model)."
        )

    if cleaned != raw.strip():
        logger.info(
            "Stripped safety metadata prefix. "
            "Before: %r | After: %r",
            raw[:100], cleaned[:100],
        )

    return cleaned


# ─── OpenRouter / Groq LLM wrapper ───────────────────────────────────────────

class OpenRouterLLM(BaseChatModel):
    """
    Thin BaseChatModel that posts to any OpenAI-compatible endpoint
    (OpenRouter, Groq, etc.) via raw httpx.

    Completely bypasses langchain-openai's Pydantic deserialisation so
    .model_dump() can never crash on a non-Pydantic response object.

    Applies _clean_llm_content() to strip Groq safety metadata before
    returning the AIMessage to downstream LCEL components.
    """

    model_name: str
    api_key: str
    base_url: str
    temperature: float = 0.2
    max_tokens: int = 3000
    timeout: int = 90
    extra_headers: dict = {}

    @property
    def _llm_type(self) -> str:
        return "openrouter"

    def _convert_messages(self, messages: List[BaseMessage]) -> List[dict]:
        role_map = {
            "human": "user",
            "ai": "assistant",
            "system": "system",
            "function": "function",
            "tool": "tool",
        }
        return [
            {"role": role_map.get(m.type, "user"), "content": m.content}
            for m in messages
        ]

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        payload: dict = {
            "model": self.model_name,
            "messages": self._convert_messages(messages),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if stop:
            payload["stop"] = stop

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8501",
            "X-Title": "SmartRepo AI",
            **self.extra_headers,
        }

        url = self.base_url.rstrip("/") + "/chat/completions"
        logger.debug("POST %s  model=%s", url, self.model_name)

        # ── Step 1: HTTP call ──────────────────────────────────────────────
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=payload, headers=headers)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"LLM provider returned HTTP {exc.response.status_code}: "
                f"{exc.response.text}"
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Network error contacting LLM provider: {exc}"
            ) from exc

        # ── Step 1 (debug): log full raw response ──────────────────────────
        data: dict = response.json()
        logger.debug("Raw API response: %s", data)

        # ── Step 2: extract choices[0].message.content ─────────────────────
        try:
            choices = data.get("choices", [])
            if not choices:
                raise ValueError(
                    f"API response contains no choices. Full response: {data}"
                )
            raw_content: str = choices[0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                f"Unexpected API response structure — could not extract "
                f"choices[0].message.content. Full response: {data}"
            ) from exc

        # Log raw content BEFORE cleaning (Step 6 debug log)
        logger.info(
            "[DEBUG] Raw choices[0].message.content: %r",
            raw_content[:300],
        )

        # ── Step 5: strip Groq/Llama Guard safety metadata ─────────────────
        cleaned_content = _clean_llm_content(raw_content)

        # Log cleaned content (Step 6)
        logger.info(
            "[DEBUG] Cleaned content (first 200 chars): %r",
            cleaned_content[:200],
        )

        # Wrap in proper LangChain types — no Pydantic model_dump() anywhere
        return ChatResult(
            generations=[
                ChatGeneration(message=AIMessage(content=cleaned_content))
            ]
        )

    @property
    def _identifying_params(self) -> dict:
        return {
            "model_name": self.model_name,
            "base_url": self.base_url,
            "temperature": self.temperature,
        }


def _get_llm() -> OpenRouterLLM:
    return OpenRouterLLM(
        model_name=settings.OPENAI_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_API_BASE,
        temperature=0.2,
        max_tokens=3000,
        timeout=90,
    )


# ─── Repo Q&A — Hybrid RAG ───────────────────────────────────────────────────

_REPO_QA_SYSTEM = """\
You are an expert software engineer and code reviewer acting as an AI assistant
for the SmartRepo AI platform.

Your task is to answer questions about a specific software repository using ONLY
the source code context provided below. Never invent code, file names, or
functionality that is not present in the context.

When answering, always structure your response as follows:

1. **Direct Answer** — Answer the question immediately and clearly.

2. **File(s) Involved** — List each relevant file with its path.

3. **Explanation** — For each file or component:
   - Purpose of the file / class / function
   - Key logic and execution flow
   - Important dependencies or related files

4. **Code References** — Quote relevant snippets using markdown code blocks
   with the appropriate language tag.

5. **Related Components** — Mention other files or functions that interact
   with the subject, if visible in the context.

If the requested file, function, or class does NOT appear in the provided
context, state explicitly:
"The requested [file/function/class] was not found in the indexed repository."

Do NOT guess or hallucinate. If the context is insufficient, say so.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REPOSITORY CONTEXT:
{context}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"""

_REPO_QA_HUMAN = "Question: {question}"

_REPO_QA_PROMPT = ChatPromptTemplate.from_messages([
    ("system", _REPO_QA_SYSTEM),
    ("human", _REPO_QA_HUMAN),
])


def ask_repository(question: str) -> str:
    """
    Hybrid RAG pipeline:
      1. Vector retriever — raises RuntimeError if repo not indexed
      2. hybrid_retrieve() — metadata lookup + vector search + merge
      3. format_context() — rich file-path-labelled context blocks
      4. LLM generation — answer stripped of any safety metadata prefix

    Returns the cleaned LLM answer as a plain string.
    """
    # Ensure something is indexed
    vector_retriever = get_retriever()

    # Hybrid retrieval
    logger.info("=== ask_repository: %r ===", question[:80])
    docs = hybrid_retrieve(question, vector_retriever)

    # Format context
    context = format_context(docs)
    logger.info(
        "[DEBUG] Final merged context: %d chunks, %d chars",
        len(docs), len(context),
    )

    # LLM generation (safety stripping happens inside _generate)
    llm = _get_llm()
    chain = _REPO_QA_PROMPT | llm | StrOutputParser()
    answer: str = chain.invoke({"context": context, "question": question})

    # Step 3 / Step 6: log what FastAPI will return
    logger.info(
        "[DEBUG] FastAPI /ask will return: {\"answer\": %r...}",
        answer[:120],
    )
    return answer


# ─── Error explanation — direct LLM ──────────────────────────────────────────

_ERROR_SYSTEM = """\
You are SmartRepo AI, a senior debugging assistant fluent in Python, Java,
JavaScript, TypeScript, Go, Rust, C#, Spring Boot, FastAPI, NestJS, Node.js,
and other common stacks.

A developer has pasted an error message or stack trace. Your job is to:

1. **Root Cause** — Identify exactly what went wrong and why.
2. **Plain English** — Explain the error so a junior developer can understand.
3. **Likely Causes** — Bullet list of the most common reasons.
4. **Fix Steps** — Concrete, numbered steps to resolve the issue.
5. **Code Example** — Show a corrected snippet if relevant.

Be concise and accurate. Do not add unnecessary preamble or filler."""

_ERROR_HUMAN = "Here is the error:\n\n{error}"

_ERROR_PROMPT = ChatPromptTemplate.from_messages([
    ("system", _ERROR_SYSTEM),
    ("human", _ERROR_HUMAN),
])


def explain_error(error_text: str) -> str:
    """Direct LLM chain — no retrieval needed for error explanation."""
    llm = _get_llm()
    chain = _ERROR_PROMPT | llm | StrOutputParser()
    logger.info("Error explanation — %d chars input.", len(error_text))
    answer: str = chain.invoke({"error": error_text})
    logger.info(
        "[DEBUG] FastAPI /error will return: {\"answer\": %r...}",
        answer[:120],
    )
    return answer
