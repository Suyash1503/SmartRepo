"""
components.py — Reusable Streamlit UI components for SmartRepo AI.
All rendering logic lives here; app.py only orchestrates.
"""

import streamlit as st
from typing import Optional


# ─── Sidebar ──────────────────────────────────────────────────────────────────

def render_logo() -> None:
    """Brand mark in the sidebar."""
    st.markdown(
        """
        <div class="sr-logo">
            <span class="sr-logo-dot"></span>
            SmartRepo <span style="color:#6e40c9;">AI</span>
        </div>
        <p style="font-size:0.73rem;color:#6e7681;margin-top:0;font-family:'Inter',sans-serif;">
            Repository Intelligence Platform
        </p>
        """,
        unsafe_allow_html=True,
    )


def render_backend_status(is_online: bool) -> None:
    """Green / red badge showing live backend health."""
    if is_online:
        badge_class = "sr-badge-green"
        dot = "🟢"
        label = "Backend Running"
    else:
        badge_class = "sr-badge-red"
        dot = "🔴"
        label = "Backend Offline"

    st.markdown(
        f"""
        <div style="margin:0.6rem 0 1rem;">
            <div class="sr-badge {badge_class}">{dot}&nbsp;{label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_about() -> None:
    """Small informational block at the bottom of the sidebar."""
    st.markdown(
        """
        <div style="margin-top:2rem;padding-top:1rem;border-top:1px solid #30363d;">
            <p style="font-size:0.72rem;color:#6e7681;font-family:'Inter',sans-serif;line-height:1.6;">
                <strong style="color:#8b949e;">SmartRepo AI</strong><br>
                Index any GitHub repository and ask questions about the codebase using AI.<br><br>
                Built with FastAPI · LangChain · Streamlit
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─── Header ───────────────────────────────────────────────────────────────────

def render_page_header() -> None:
    """Main page title and subtitle."""
    st.markdown(
        """
        <div style="padding:0.5rem 0 1.5rem;">
            <h1 style="
                font-size:2rem;
                font-weight:700;
                letter-spacing:-0.5px;
                margin-bottom:0.3rem;
                background:linear-gradient(135deg,#e6edf3 0%,#6e40c9 100%);
                -webkit-background-clip:text;
                -webkit-text-fill-color:transparent;
            ">SmartRepo AI</h1>
            <p style="
                font-size:0.95rem;
                color:#8b949e;
                margin:0;
                font-family:'Inter',sans-serif;
            ">AI‑Powered Repository Question Answering System</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─── Repository status card ───────────────────────────────────────────────────

def render_repo_card(
    repo_url: Optional[str],
    index_status: str,
    files: int,
    chunks: int,
) -> None:
    """Metric card showing current repository state."""
    url_display = repo_url if repo_url else "—"
    status_color = "#3fb950" if index_status == "Indexed" else "#6e7681"

    st.markdown(
        f"""
        <div class="sr-card sr-card-accent" style="margin-bottom:1.4rem;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.8rem;">
                <span class="sr-section-title">Active Repository</span>
                <span style="font-size:0.75rem;font-weight:600;color:{status_color};">
                    {'✅ ' if index_status == 'Indexed' else '⬜ '}{index_status}
                </span>
            </div>
            <div class="sr-repo-pill">🔗&nbsp;{url_display}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Files Indexed", files if files else "—")
    with col2:
        st.metric("Chunks Generated", chunks if chunks else "—")
    with col3:
        st.metric("Status", index_status)


# ─── Chat ─────────────────────────────────────────────────────────────────────

def render_chat_message(role: str, content: str) -> None:
    """
    Render a single chat bubble.
    role: "user" | "assistant"
    """
    if role == "user":
        st.markdown(
            f"""
            <div style="display:flex;flex-direction:column;align-items:flex-end;margin-bottom:0.4rem;">
                <div class="sr-chat-label" style="text-align:right;">You</div>
                <div class="sr-chat-user">{content}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"""
            <div style="margin-bottom:0.4rem;">
                <div class="sr-chat-label">✦ SmartRepo AI</div>
                <div class="sr-chat-assistant">{content}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_chat_history(messages: list[dict]) -> None:
    """Render full chat history."""
    if not messages:
        st.markdown(
            """
            <div class="sr-empty">
                <div class="sr-empty-icon">💬</div>
                <p>Ask anything about your indexed repository.</p>
                <p style="font-size:0.78rem;color:#6e7681;">
                    e.g. "Where is JWT authentication implemented?"
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for msg in messages:
        render_chat_message(msg["role"], msg["content"])


def render_chat_empty_state() -> None:
    st.markdown(
        """
        <div class="sr-empty">
            <div class="sr-empty-icon">🗂️</div>
            <p>Index a repository first using the sidebar.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─── Error Explanation ────────────────────────────────────────────────────────

def render_answer_card(answer: str) -> None:
    """Display the AI answer in a styled card."""
    st.markdown(
        f'<div class="sr-answer-card">{answer}</div>',
        unsafe_allow_html=True,
    )


def render_error_empty_state() -> None:
    st.markdown(
        """
        <div class="sr-empty">
            <div class="sr-empty-icon">🐛</div>
            <p>Paste a stack trace or error above and click <strong>Explain Error</strong>.</p>
            <p style="font-size:0.78rem;color:#6e7681;">
                Supports Python, Java, Node.js, Spring Boot, FastAPI, NestJS, and more.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─── About tab ────────────────────────────────────────────────────────────────

def render_about_tab() -> None:
    """Informational content for the About tab."""
    st.markdown(
        """
        <div class="sr-card" style="margin-bottom:1rem;">
            <h3 style="margin-top:0;font-size:1.05rem;">What is SmartRepo AI?</h3>
            <p style="color:#8b949e;font-size:0.88rem;line-height:1.65;margin-bottom:0;">
                SmartRepo AI lets you index any GitHub repository and then answer questions
                about its source code using a retrieval-augmented generation (RAG) pipeline.
                Paste a GitHub URL, hit <em>Index Repository</em>, then ask anything.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    features = [
        ("🗂️", "Repository Indexing", "Clones and chunks your repo into a searchable vector store."),
        ("💬", "Natural Language Q&A", "Ask questions in plain English — no grep, no search syntax."),
        ("🐛", "Error Explainer", "Paste any stack trace and get a clear, actionable explanation."),
        ("⚡", "Fast Retrieval", "Semantic search over code chunks for accurate, context-aware answers."),
        ("🔒", "Self-hosted", "All data stays on your machine — no cloud indexing."),
    ]

    st.markdown('<div class="sr-card">', unsafe_allow_html=True)
    st.markdown('<div class="sr-section-title" style="margin-bottom:0.4rem;">Features</div>', unsafe_allow_html=True)

    for icon, title, desc in features:
        st.markdown(
            f"""
            <div class="sr-about-feature">
                <span class="sr-about-icon">{icon}</span>
                <span><strong style="color:#e6edf3;">{title}</strong> — {desc}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        """
        <div class="sr-card" style="margin-top:1rem;">
            <div class="sr-section-title" style="margin-bottom:0.6rem;">Quick Start</div>
            <ol style="color:#8b949e;font-size:0.88rem;line-height:2;padding-left:1.2rem;margin:0;">
                <li>Paste a GitHub repository URL in the sidebar.</li>
                <li>Click <strong style="color:#e6edf3;">Index Repository</strong> and wait for confirmation.</li>
                <li>Switch to the <strong style="color:#e6edf3;">Repository Chat</strong> tab.</li>
                <li>Type your question and click <strong style="color:#e6edf3;">Ask</strong>.</li>
            </ol>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─── Utility ──────────────────────────────────────────────────────────────────

def render_error_box(message: str) -> None:
    """Consistent error display."""
    st.error(f"❌ {message}")


def render_success_box(message: str) -> None:
    """Consistent success display."""
    st.success(f"✅ {message}")


def render_section_title(title: str) -> None:
    st.markdown(
        f'<div class="sr-section-title">{title}</div>',
        unsafe_allow_html=True,
    )
