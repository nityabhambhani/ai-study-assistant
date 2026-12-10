"""Main Streamlit entry point for the AI Study Assistant."""

import streamlit as st

from config.settings import APP_TITLE, FEATURES, HOME_PAGE, NAV_OPTIONS, get_gemini_api_key
from features import PAGE_RENDERERS
from features.ui_helpers import inject_app_styles

NAV_LABELS: dict[str, str] = {
    HOME_PAGE: "🏠 Welcome",
    **{feature.name: f"{feature.icon} {feature.name}" for feature in FEATURES},
}


def _render_sidebar() -> str:
    """Render sidebar navigation and environment status."""
    with st.sidebar:
        st.markdown(f"### 🎓 {APP_TITLE}")
        st.caption("Focused AI learning workspace")
        st.divider()

        if "nav_page" not in st.session_state:
            st.session_state["nav_page"] = HOME_PAGE

        selected = st.radio(
            "Navigation",
            options=list(NAV_OPTIONS),
            format_func=lambda name: NAV_LABELS.get(name, name),
            key="nav_page",
            label_visibility="collapsed",
        )

        st.divider()
        if get_gemini_api_key():
            st.markdown(
                '<div class="sidebar-status">🟢 <strong>Gemini API</strong><br/>Key configured</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="sidebar-status">⚪ <strong>Gemini API</strong><br/>Add <code>GEMINI_API_KEY</code> in <code>.env</code></div>',
                unsafe_allow_html=True,
            )

    return selected


def main() -> None:
    """Configure and run the Streamlit dashboard."""
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_app_styles()

    selected_page = _render_sidebar()
    render_page = PAGE_RENDERERS.get(selected_page, PAGE_RENDERERS[HOME_PAGE])
    render_page()


if __name__ == "__main__":
    main()
