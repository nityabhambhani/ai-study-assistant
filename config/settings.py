"""Application settings and shared metadata loaded from environment variables."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_TITLE = "AI Study Assistant"
APP_SUBTITLE = "LLM-powered workspace for smarter studying and revision."
HOME_PAGE = "Welcome"
ACADEMIC_LEVEL_LABEL = "Academic Level"
ACADEMIC_LEVEL_OPTIONS: tuple[str, ...] = ("School", "Undergraduate", "Advanced")
_PLACEHOLDER_API_KEY = "your_gemini_api_key_here"


class GeminiAPIKeyLookupError(RuntimeError):
    """Raised when the configured API key cannot be read from Streamlit secrets."""


@dataclass(frozen=True)
class FeatureSpec:
    """Metadata describing a study assistant module."""

    name: str
    icon: str
    tagline: str
    description: str


FEATURES: tuple[FeatureSpec, ...] = (
    FeatureSpec(
        name="AI Tutor",
        icon="🧑‍🏫",
        tagline="Simple, step-by-step topic explanations",
        description="Break down complex concepts at your chosen difficulty level with clear examples and analogies.",
    ),
    FeatureSpec(
        name="Quiz Generator",
        icon="📝",
        tagline="Multiple-choice practice with explanations",
        description="Turn any topic or study passage into customizable MCQs with answer keys and reasoning.",
    ),
    FeatureSpec(
        name="Notes Generator",
        icon="📒",
        tagline="Structured, exam-ready revision notes",
        description="Transform topics or raw lecture text into clean outlines, Cornell notes, or cheat sheets.",
    ),
    FeatureSpec(
        name="Flashcard Generator",
        icon="🃏",
        tagline="Active-recall Q&A study decks",
        description="Create interactive question-and-answer flashcards for fast review and retention.",
    ),
)

NAV_OPTIONS: tuple[str, ...] = (HOME_PAGE, *(feature.name for feature in FEATURES))


def _normalize_api_key(value: object) -> str | None:
    """Return a stripped API key or None if blank or placeholder."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or cleaned == _PLACEHOLDER_API_KEY:
        return None
    return cleaned


def get_gemini_api_key() -> str | None:
    """Return the Gemini API key from the environment or Streamlit secrets."""
    env_key = _normalize_api_key(os.getenv("GEMINI_API_KEY"))
    if env_key:
        return env_key

    try:
        import streamlit as st
        from streamlit.errors import StreamlitSecretNotFoundError
    except ImportError:
        raise GeminiAPIKeyLookupError(
            "Unable to access Streamlit secrets to check GEMINI_API_KEY."
        ) from None

    try:
        secret_value = st.secrets.get("GEMINI_API_KEY")
    except (KeyError, FileNotFoundError, StreamlitSecretNotFoundError):
        return None
    except Exception:
        raise GeminiAPIKeyLookupError(
            "Unable to read GEMINI_API_KEY from Streamlit secrets."
        ) from None

    return _normalize_api_key(secret_value)
