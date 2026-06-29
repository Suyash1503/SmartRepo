"""
styles.py — Global CSS injected into the Streamlit app.
Design system: deep navy base, electric indigo accent, monospace code feel.
"""

GLOBAL_CSS = """
<style>
/* ── Google Fonts ── */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Root tokens ── */
:root {
    --bg-base:        #0d1117;
    --bg-surface:     #161b22;
    --bg-elevated:    #1c2230;
    --bg-hover:       #21262d;
    --border:         #30363d;
    --border-subtle:  #21262d;

    --accent:         #6e40c9;
    --accent-bright:  #7c5cbf;
    --accent-glow:    rgba(110, 64, 201, 0.25);
    --accent-dim:     rgba(110, 64, 201, 0.12);

    --green:          #3fb950;
    --green-dim:      rgba(63, 185, 80, 0.15);
    --red:            #f85149;
    --red-dim:        rgba(248, 81, 73, 0.15);
    --yellow:         #d29922;
    --yellow-dim:     rgba(210, 153, 34, 0.15);

    --text-primary:   #e6edf3;
    --text-secondary: #8b949e;
    --text-muted:     #6e7681;

    --radius-sm:      6px;
    --radius-md:      10px;
    --radius-lg:      14px;
    --radius-xl:      20px;

    --font-sans:      'Inter', system-ui, sans-serif;
    --font-mono:      'JetBrains Mono', 'Fira Code', monospace;
}

/* ── App shell ── */
.stApp {
    background-color: var(--bg-base) !important;
    font-family: var(--font-sans) !important;
    color: var(--text-primary) !important;
}

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background-color: var(--bg-surface) !important;
    border-right: 1px solid var(--border) !important;
}
[data-testid="stSidebar"] .stMarkdown,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] p {
    color: var(--text-primary) !important;
}

/* ── Main content padding ── */
.main .block-container {
    padding: 2rem 2.5rem !important;
    max-width: 1100px !important;
}

/* ── Typography ── */
h1, h2, h3, h4 {
    font-family: var(--font-sans) !important;
    color: var(--text-primary) !important;
    font-weight: 600 !important;
    letter-spacing: -0.3px;
}

/* ── Inputs ── */
.stTextInput > div > div > input,
.stTextArea > div > div > textarea {
    background-color: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    color: var(--text-primary) !important;
    font-family: var(--font-sans) !important;
    font-size: 0.9rem !important;
    transition: border-color 0.2s;
}
.stTextInput > div > div > input:focus,
.stTextArea > div > div > textarea:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-glow) !important;
}
.stTextArea > div > div > textarea {
    font-family: var(--font-mono) !important;
    font-size: 0.82rem !important;
}

/* ── Primary buttons ── */
.stButton > button[kind="primary"],
.stButton > button {
    background: linear-gradient(135deg, var(--accent), var(--accent-bright)) !important;
    color: #fff !important;
    border: none !important;
    border-radius: var(--radius-md) !important;
    font-family: var(--font-sans) !important;
    font-size: 0.88rem !important;
    font-weight: 600 !important;
    padding: 0.55rem 1.4rem !important;
    cursor: pointer !important;
    transition: opacity 0.2s, transform 0.1s !important;
    letter-spacing: 0.2px;
}
.stButton > button:hover:not(:disabled) {
    opacity: 0.88 !important;
    transform: translateY(-1px) !important;
}
.stButton > button:disabled {
    opacity: 0.4 !important;
    cursor: not-allowed !important;
}

/* ── Tabs ── */
.stTabs [data-baseweb="tab-list"] {
    background-color: var(--bg-surface) !important;
    border-radius: var(--radius-lg) !important;
    padding: 4px !important;
    gap: 2px !important;
    border: 1px solid var(--border) !important;
}
.stTabs [data-baseweb="tab"] {
    background-color: transparent !important;
    color: var(--text-secondary) !important;
    border-radius: var(--radius-md) !important;
    font-family: var(--font-sans) !important;
    font-size: 0.87rem !important;
    font-weight: 500 !important;
    padding: 0.5rem 1.2rem !important;
    transition: all 0.2s !important;
}
.stTabs [aria-selected="true"] {
    background-color: var(--accent) !important;
    color: #fff !important;
}

/* ── Metrics ── */
[data-testid="stMetric"] {
    background-color: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    padding: 1rem 1.2rem !important;
}
[data-testid="stMetricLabel"] {
    color: var(--text-secondary) !important;
    font-size: 0.78rem !important;
    text-transform: uppercase !important;
    letter-spacing: 0.5px !important;
}
[data-testid="stMetricValue"] {
    color: var(--text-primary) !important;
    font-size: 1.6rem !important;
    font-weight: 700 !important;
}

/* ── Divider ── */
hr {
    border-color: var(--border) !important;
    margin: 1.2rem 0 !important;
}

/* ── Success / Error / Info boxes ── */
.stAlert {
    border-radius: var(--radius-md) !important;
    font-family: var(--font-sans) !important;
    font-size: 0.88rem !important;
}

/* ── Spinner text ── */
.stSpinner > div {
    color: var(--text-secondary) !important;
}

/* ── Custom card ── */
.sr-card {
    background-color: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 1.4rem 1.6rem;
    margin-bottom: 1rem;
}
.sr-card-accent {
    border-left: 3px solid var(--accent);
}

/* ── Logo / brand ── */
.sr-logo {
    font-family: var(--font-sans);
    font-size: 1.35rem;
    font-weight: 700;
    color: var(--text-primary);
    letter-spacing: -0.4px;
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 0.2rem;
}
.sr-logo-dot {
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--accent);
    box-shadow: 0 0 8px var(--accent);
}

/* ── Status badge ── */
.sr-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.78rem;
    font-weight: 500;
    padding: 3px 10px;
    border-radius: 100px;
    font-family: var(--font-sans);
}
.sr-badge-green {
    background-color: var(--green-dim);
    color: var(--green);
    border: 1px solid rgba(63,185,80,0.3);
}
.sr-badge-red {
    background-color: var(--red-dim);
    color: var(--red);
    border: 1px solid rgba(248,81,73,0.3);
}

/* ── Chat bubbles ── */
.sr-chat-user {
    background-color: var(--accent-dim);
    border: 1px solid var(--accent-glow);
    border-radius: var(--radius-lg) var(--radius-lg) 4px var(--radius-lg);
    padding: 0.85rem 1.1rem;
    margin-bottom: 0.6rem;
    color: var(--text-primary);
    font-size: 0.9rem;
    line-height: 1.55;
    max-width: 85%;
    margin-left: auto;
    word-break: break-word;
}
.sr-chat-assistant {
    background-color: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg) var(--radius-lg) var(--radius-lg) 4px;
    padding: 0.85rem 1.1rem;
    margin-bottom: 1rem;
    color: var(--text-primary);
    font-size: 0.9rem;
    line-height: 1.6;
    max-width: 90%;
    word-break: break-word;
}
.sr-chat-label {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: var(--text-muted);
    margin-bottom: 4px;
    font-family: var(--font-sans);
}

/* ── Section headings inside app ── */
.sr-section-title {
    font-size: 0.75rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: var(--text-muted);
    margin-bottom: 0.6rem;
}

/* ── Error output card ── */
.sr-answer-card {
    background-color: var(--bg-surface);
    border: 1px solid var(--border);
    border-left: 3px solid var(--accent);
    border-radius: var(--radius-lg);
    padding: 1.2rem 1.4rem;
    font-size: 0.9rem;
    line-height: 1.65;
    color: var(--text-primary);
    word-break: break-word;
    white-space: pre-wrap;
}

/* ── Repo info pill ── */
.sr-repo-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 100px;
    padding: 4px 12px;
    font-size: 0.8rem;
    color: var(--text-secondary);
    font-family: var(--font-mono);
    word-break: break-all;
}

/* ── About section ── */
.sr-about-feature {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 0.7rem 0;
    border-bottom: 1px solid var(--border-subtle);
    font-size: 0.88rem;
    color: var(--text-secondary);
}
.sr-about-feature:last-child {
    border-bottom: none;
}
.sr-about-icon {
    font-size: 1rem;
    flex-shrink: 0;
    margin-top: 1px;
}

/* ── Empty state ── */
.sr-empty {
    text-align: center;
    padding: 3rem 1rem;
    color: var(--text-muted);
    font-size: 0.88rem;
}
.sr-empty-icon {
    font-size: 2.5rem;
    margin-bottom: 0.6rem;
}
</style>
"""


def inject_css() -> str:
    """Return the full CSS block for st.markdown injection."""
    return GLOBAL_CSS
