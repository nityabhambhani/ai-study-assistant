"""Welcome dashboard page with project overview and feature cards."""

import streamlit as st

from config.settings import APP_SUBTITLE, APP_TITLE, FEATURES, get_gemini_api_key


def _navigate_to(page_name: str) -> None:
    """Update the active sidebar navigation page in session state."""
    st.session_state["nav_page"] = page_name


def render() -> None:
    """Render the welcome page with project description and feature cards."""
    st.markdown(
        f"""
        <div class="hero-card">
            <div class="hero-badge">Your AI-powered study workspace</div>
            <h1 class="hero-title">🎓 {APP_TITLE}</h1>
            <p class="hero-subtitle">{APP_SUBTITLE}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    api_status = "Configured" if get_gemini_api_key() else "Not configured"
    col1, col2 = st.columns(2)
    col1.metric("Learning Modules", f"{len(FEATURES)}")
    col2.metric("Gemini API Key", api_status)

    st.markdown("### Explore Modules")
    st.write(
        "Choose a tool below or from the sidebar to get started. "
        "Learn smarter with AI-powered explanations, quizzes, notes, and flashcards."
    )

    columns = st.columns(2, gap="medium")
    for idx, feature in enumerate(FEATURES):
        with columns[idx % 2]:
            with st.container(border=True):
                st.markdown(f"#### {feature.icon} {feature.name}")
                st.caption(feature.tagline)
                st.write(feature.description)
                st.button(
                    f"Open {feature.name}",
                    key=f"open_{feature.name}",
                    width="stretch",
                    on_click=_navigate_to,
                    args=(feature.name,),
                )
