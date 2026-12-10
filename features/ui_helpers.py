"""Shared Streamlit UI design system, styling, and layout helpers."""

from collections.abc import Iterator
from contextlib import contextmanager
from html import escape

import streamlit as st

APP_STYLES = """
<style>
:root {
    --study-accent: var(--primary-color, #4f46e5);
    --study-border: color-mix(in srgb, var(--text-color, #1f2937) 16%, transparent);
    --study-surface: var(--secondary-background-color, rgba(128, 128, 128, 0.04));
    --study-radius: 0.9rem;
}

[data-testid="stMainBlockContainer"] {
    max-width: 880px;
    margin: 0 auto;
    padding: 2.25rem 1.5rem 3.5rem;
}

[data-testid="stMainBlockContainer"] h1,
[data-testid="stMainBlockContainer"] h2,
[data-testid="stMainBlockContainer"] h3 {
    letter-spacing: -0.015em;
}

[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] li {
    line-height: 1.62;
}

.study-page-header {
    margin-bottom: 1.5rem;
}

.study-page-header h1 {
    font-size: clamp(1.75rem, 4vw, 2.2rem);
    line-height: 1.2;
    margin: 0 0 0.45rem;
}

.study-page-header p {
    color: var(--text-color);
    opacity: 0.78;
    margin: 0;
    max-width: 68ch;
}

.study-eyebrow {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    padding: 0.18rem 0.55rem;
    border-radius: 999px;
    color: var(--study-accent);
    background: color-mix(in srgb, var(--study-accent) 11%, transparent);
    margin-bottom: 0.45rem;
}

.hero-card {
    padding: 1.65rem 1.75rem;
    border-radius: 1rem;
    background: linear-gradient(135deg, rgba(79, 70, 229, 0.11), rgba(59, 130, 246, 0.06));
    border: 1px solid var(--study-border);
    margin-bottom: 1.25rem;
}

.hero-badge {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    background: rgba(79, 70, 229, 0.14);
    margin-bottom: 0.65rem;
}

.hero-title {
    margin: 0 0 0.4rem 0;
    font-size: 2rem;
    line-height: 1.2;
}

.hero-subtitle {
    margin: 0;
    font-size: 1rem;
    opacity: 0.86;
}

.st-key-study-intro-card,
.st-key-study-result-card,
.st-key-study-empty-card,
.st-key-quiz-question-card,
.st-key-flashcard-card,
.st-key-notes-result-card,
.st-key-quiz-result-card,
[class*="st-key-quiz-result-card-"] {
    border-radius: var(--study-radius) !important;
}

.st-key-study-intro-card {
    background: var(--study-surface);
    border-color: var(--study-border) !important;
    margin-bottom: 1.25rem;
}

.st-key-study-empty-card {
    background: var(--study-surface);
    text-align: center;
    border-color: var(--study-border) !important;
}

.st-key-notes-result-card [data-testid="stExpander"],
.st-key-quiz-result-card [data-testid="stExpander"] {
    border-radius: 0.75rem;
    margin-bottom: 0.45rem;
}

[data-testid="stMainBlockContainer"] input,
[data-testid="stMainBlockContainer"] textarea,
[data-testid="stMainBlockContainer"] [data-baseweb="select"] > div {
    border-radius: 0.65rem;
}

[data-testid="stMainBlockContainer"] input:focus,
[data-testid="stMainBlockContainer"] textarea:focus,
[data-testid="stMainBlockContainer"] [data-baseweb="select"]:focus-within {
    border-color: var(--study-accent);
    box-shadow: 0 0 0 1px var(--study-accent);
}

[data-testid="stMainBlockContainer"] [data-testid="stButton"] > button,
[data-testid="stMainBlockContainer"] [data-testid="stFormSubmitButton"] > button,
[data-testid="stMainBlockContainer"] [data-testid="stDownloadButton"] > button {
    min-height: 2.55rem;
    border-radius: 0.6rem;
    font-weight: 500;
    transition: filter 0.15s ease, border-color 0.15s ease;
}

[data-testid="stMainBlockContainer"] [data-testid="stButton"] > button:focus-visible,
[data-testid="stMainBlockContainer"] [data-testid="stFormSubmitButton"] > button:focus-visible,
[data-testid="stMainBlockContainer"] [data-testid="stDownloadButton"] > button:focus-visible {
    outline: 2px solid var(--study-accent);
    outline-offset: 2px;
}

.st-key-quiz-question-card [data-testid="stRadio"] div[role="radiogroup"] label {
    border: 1px solid var(--study-border);
    border-radius: 0.7rem;
    padding: 0.65rem 0.9rem;
    background: var(--study-surface);
    transition: border-color 0.15s ease, background-color 0.15s ease;
}

.st-key-quiz-question-card [data-testid="stRadio"] div[role="radiogroup"] label:hover {
    border-color: color-mix(in srgb, var(--study-accent) 70%, transparent);
}

.st-key-quiz-question-card [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {
    border-color: var(--study-accent);
    background: color-mix(in srgb, var(--study-accent) 10%, transparent);
}

.st-key-quiz-question-card [data-testid="stRadio"] label:focus-within {
    outline: 2px solid var(--study-accent);
    outline-offset: 2px;
}

.st-key-flashcard-card {
    max-width: 680px;
    margin: 0 auto 1rem;
}

.st-key-flashcard-card-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    margin-bottom: 0.25rem;
}

.st-key-flashcard-question {
    box-sizing: border-box;
    border-radius: 0.75rem !important;
    min-height: 11rem;
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    justify-content: center;
    text-align: center;
    background: color-mix(in srgb, var(--study-accent) 7%, transparent);
    border: 1px solid color-mix(in srgb, var(--study-accent) 18%, transparent);
}

.st-key-flashcard-answer {
    box-sizing: border-box;
    border-radius: 0.75rem !important;
    margin-top: 1rem;
    padding: 1.15rem 1.35rem;
    border-color: color-mix(in srgb, var(--study-accent) 25%, transparent) !important;
    background: color-mix(in srgb, var(--study-accent) 4%, var(--study-surface));
    text-align: left;
}

.st-key-flashcard-card-header [data-testid="stCaptionContainer"] {
    margin: 0;
}

.st-key-flashcard-controls,
.st-key-flashcard-actions {
    max-width: 680px;
    margin: 0 auto;
}

.st-key-flashcard-actions {
    padding-top: 0.35rem;
}

.st-key-flashcard-controls [data-testid="stButton"] > button,
.st-key-flashcard-actions [data-testid="stButton"] > button {
    width: 100%;
    min-height: 2.8rem;
    white-space: nowrap;
}

.st-key-flashcard-question [data-testid="stMarkdownContainer"] h3 {
    font-size: clamp(1.12rem, 2.6vw, 1.45rem);
    line-height: 1.48;
    margin: 0.35rem 0 0 0;
}

.sidebar-status {
    font-size: 0.82rem;
    padding: 0.55rem 0.75rem;
    border-radius: 0.6rem;
    border: 1px solid var(--study-border);
    background: var(--study-surface);
    line-height: 1.4;
}

@media (max-width: 640px) {
    [data-testid="stMainBlockContainer"] {
        padding: 1.25rem 0.9rem 2.5rem 0.9rem;
    }

    .study-page-header {
        margin-bottom: 1.15rem;
    }

    .hero-card {
        padding: 1.15rem 1.1rem;
    }

    .hero-title {
        font-size: 1.6rem;
    }

    .st-key-flashcard-question {
        min-height: 9rem;
        padding: 1rem;
    }

    .st-key-flashcard-answer {
        padding: 1rem;
    }

    .st-key-flashcard-controls [data-testid="stButton"] > button,
    .st-key-flashcard-actions [data-testid="stButton"] > button {
        padding-left: 0.35rem;
        padding-right: 0.35rem;
        font-size: 0.88rem;
    }

    .st-key-study-intro-card,
    .st-key-study-result-card,
    .st-key-notes-result-card,
    .st-key-quiz-result-card,
    [class*="st-key-quiz-result-card-"] {
        padding: 0.9rem;
    }
}
</style>
"""


def inject_app_styles() -> None:
    """Inject the unified application stylesheet once per run."""
    st.markdown(APP_STYLES, unsafe_allow_html=True)


def render_page_header(icon: str, title: str, subtitle: str) -> None:
    """Render a consistent, accessible header block for a study module."""
    st.markdown(
        f"""
        <header class="study-page-header">
            <h1>{escape(icon)} {escape(title)}</h1>
            <p>{escape(subtitle)}</p>
        </header>
        """,
        unsafe_allow_html=True,
    )


def render_eyebrow(label: str) -> None:
    """Render a subtle uppercase section or card badge."""
    st.markdown(
        f'<div class="study-eyebrow">{escape(label)}</div>',
        unsafe_allow_html=True,
    )


@contextmanager
def render_intro_card(title: str, description: str) -> Iterator[None]:
    """Provide a consistent setup card container across study modules."""
    with st.container(border=True, key="study-intro-card"):
        st.markdown(f"### {title}")
        st.caption(description)
        yield


def render_empty_state(title: str, hint: str) -> None:
    """Display a calm, clean empty state before content is generated."""
    with st.container(border=True, key="study-empty-card"):
        st.markdown(f"**{title}**")
        st.caption(hint)


@contextmanager
def generation_loading(message: str) -> Iterator[None]:
    """Provide a consistent loading state around Gemini requests."""
    with st.spinner(message):
        yield


def render_generation_error(error: Exception | str) -> None:
    """Show a consistent, actionable message when a generation request fails."""
    st.error(str(error))
