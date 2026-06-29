"""
app.py — SmartRepo AI Streamlit frontend entry point.
Orchestrates pages, state, and API calls. No business logic lives here.
"""

import time
import streamlit as st

import api
import components as c
from styles import inject_css

# ─── Page config (must be first Streamlit call) ───────────────────────────────

st.set_page_config(
    page_title="SmartRepo AI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Inject global CSS ────────────────────────────────────────────────────────

st.markdown(inject_css(), unsafe_allow_html=True)

# ─── Session state defaults ───────────────────────────────────────────────────

defaults: dict = {
    "chat_history": [],          # list[{"role": str, "content": str}]
    "repo_url": "",              # last successfully indexed URL
    "index_status": "Not Indexed",
    "files_indexed": 0,
    "chunks_generated": 0,
    "backend_online": False,
    "last_health_check": 0.0,   # epoch seconds
    "indexing": False,
    "asking": False,
    "explaining": False,
    "error_answer": "",
}
for key, val in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = val

# ─── Background health check (throttled to every 8 s) ────────────────────────

def maybe_refresh_health() -> None:
    now = time.time()
    if now - st.session_state.last_health_check > 8:
        result = api.health_check()
        st.session_state.backend_online = result is not None
        st.session_state.last_health_check = now

maybe_refresh_health()

# ─── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    c.render_logo()
    c.render_backend_status(st.session_state.backend_online)

    st.divider()
    st.markdown(
        '<div class="sr-section-title">Repository</div>',
        unsafe_allow_html=True,
    )

    repo_input = st.text_input(
        "GitHub Repository URL",
        placeholder="https://github.com/user/repo.git",
        label_visibility="collapsed",
        key="repo_input_widget",
    )

    index_disabled = st.session_state.indexing or not st.session_state.backend_online

    if st.button(
        "⚡ Index Repository",
        disabled=index_disabled,
        use_container_width=True,
        key="btn_index",
    ):
        if not repo_input.strip():
            c.render_error_box("Please enter a repository URL.")
        else:
            st.session_state.indexing = True
            with st.spinner("Indexing repository — this may take a moment…"):
                try:
                    result = api.index_repository(repo_input.strip())
                    st.session_state.repo_url = repo_input.strip()
                    st.session_state.index_status = "Indexed"
                    st.session_state.files_indexed = result.get("files", 0)
                    st.session_state.chunks_generated = result.get("chunks", 0)
                    st.session_state.chat_history = []   # reset chat on new repo
                    st.session_state.error_answer = ""
                    c.render_success_box(
                        f"Repository Indexed Successfully — "
                        f"{result.get('files', 0)} files · {result.get('chunks', 0)} chunks"
                    )
                except (ValueError, ConnectionError, TimeoutError, RuntimeError) as exc:
                    c.render_error_box(str(exc))
                finally:
                    st.session_state.indexing = False

    if st.session_state.index_status == "Indexed":
        st.markdown(
            f"""
            <div style="margin-top:0.8rem;padding:0.7rem;background:#161b22;border:1px solid #30363d;
                        border-radius:8px;font-size:0.78rem;color:#3fb950;">
                ✅&nbsp; Indexed Successfully<br>
                <span style="color:#6e7681;font-family:'JetBrains Mono',monospace;font-size:0.72rem;
                             word-break:break-all;">
                    {st.session_state.files_indexed} files &middot;
                    {st.session_state.chunks_generated} chunks
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    c.render_sidebar_about()

# ─── Main content ─────────────────────────────────────────────────────────────

c.render_page_header()

# Repository overview card
c.render_repo_card(
    repo_url=st.session_state.repo_url or None,
    index_status=st.session_state.index_status,
    files=st.session_state.files_indexed,
    chunks=st.session_state.chunks_generated,
)

# ─── Tabs ─────────────────────────────────────────────────────────────────────

tab_chat, tab_error, tab_about = st.tabs([
    "💬  Repository Chat",
    "🐛  Error Explanation",
    "ℹ️  About",
])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Repository Chat
# ══════════════════════════════════════════════════════════════════════════════

with tab_chat:
    st.markdown(
        '<div class="sr-section-title" style="margin-bottom:1rem;">Chat with your codebase</div>',
        unsafe_allow_html=True,
    )

    # Chat history display
    chat_container = st.container()
    with chat_container:
        if st.session_state.index_status != "Indexed":
            c.render_chat_empty_state()
        else:
            c.render_chat_history(st.session_state.chat_history)

    # Input row
    if st.session_state.index_status == "Indexed":
        st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
        col_input, col_btn = st.columns([5, 1])
        with col_input:
            question = st.text_input(
                "Ask a question",
                placeholder="e.g. Where is JWT authentication implemented?",
                label_visibility="collapsed",
                key="chat_question_input",
                disabled=st.session_state.asking,
            )
        with col_btn:
            ask_clicked = st.button(
                "Ask →",
                use_container_width=True,
                disabled=st.session_state.asking or not st.session_state.backend_online,
                key="btn_ask",
            )

        if ask_clicked and question.strip():
            st.session_state.asking = True
            st.session_state.chat_history.append({"role": "user", "content": question.strip()})
            with st.spinner("Thinking…"):
                try:
                    result = api.ask_question(question.strip())
                    answer = result.get("answer", "No answer returned.")
                    st.session_state.chat_history.append({"role": "assistant", "content": answer})
                except (ValueError, ConnectionError, TimeoutError, RuntimeError) as exc:
                    st.session_state.chat_history.append({
                        "role": "assistant",
                        "content": f"⚠️ Error: {exc}",
                    })
                finally:
                    st.session_state.asking = False
            st.rerun()

        elif ask_clicked and not question.strip():
            c.render_error_box("Please type a question first.")

        # Clear chat button
        if st.session_state.chat_history:
            if st.button("🗑️ Clear chat", key="btn_clear_chat"):
                st.session_state.chat_history = []
                st.rerun()
    else:
        st.info("ℹ️ Index a repository using the sidebar to start chatting.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Error Explanation
# ══════════════════════════════════════════════════════════════════════════════

with tab_error:
    st.markdown(
        '<div class="sr-section-title" style="margin-bottom:0.6rem;">Paste your error or stack trace</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p style="font-size:0.82rem;color:#6e7681;margin-top:0;margin-bottom:0.8rem;">'
        'Supports Python, Java, Node.js, Spring Boot, FastAPI, NestJS, Go, Rust, and more.'
        '</p>',
        unsafe_allow_html=True,
    )

    error_text = st.text_area(
        "Error input",
        height=220,
        placeholder=(
            "Paste error here, e.g.\n\n"
            "Traceback (most recent call last):\n"
            "  File \"main.py\", line 42, in <module>\n"
            "    result = db.query(Model).filter_by(id=user_id).first()\n"
            "sqlalchemy.exc.OperationalError: (psycopg2.OperationalError) "
            "could not connect to server: Connection refused"
        ),
        label_visibility="collapsed",
        key="error_input_widget",
        disabled=st.session_state.explaining,
    )

    col_explain, col_clear = st.columns([2, 1])
    with col_explain:
        explain_clicked = st.button(
            "🔍 Explain Error",
            use_container_width=True,
            disabled=st.session_state.explaining or not st.session_state.backend_online,
            key="btn_explain",
        )
    with col_clear:
        if st.button("🗑️ Clear", use_container_width=True, key="btn_clear_error"):
            st.session_state.error_answer = ""
            st.rerun()

    if explain_clicked:
        if not error_text.strip():
            c.render_error_box("Please paste an error or stack trace first.")
        else:
            st.session_state.explaining = True
            with st.spinner("Analyzing error…"):
                try:
                    result = api.explain_error(error_text.strip())
                    st.session_state.error_answer = result.get("answer", "No explanation returned.")
                except (ValueError, ConnectionError, TimeoutError, RuntimeError) as exc:
                    st.session_state.error_answer = f"⚠️ Error: {exc}"
                finally:
                    st.session_state.explaining = False
            st.rerun()

    st.markdown("<div style='height:0.8rem'></div>", unsafe_allow_html=True)

    if st.session_state.error_answer:
        c.render_section_title("AI Explanation")
        c.render_answer_card(st.session_state.error_answer)
    else:
        c.render_error_empty_state()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — About
# ══════════════════════════════════════════════════════════════════════════════

with tab_about:
    c.render_about_tab()
