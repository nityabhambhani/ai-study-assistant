"""Feature page registry for AI Study Assistant."""

from collections.abc import Callable

from config.settings import HOME_PAGE
from features import (
    flashcard_generator,
    home,
    notes_generator,
    quiz_generator,
    tutor,
)

PAGE_RENDERERS: dict[str, Callable[[], None]] = {
    HOME_PAGE: home.render,
    "AI Tutor": tutor.render,
    "Quiz Generator": quiz_generator.render,
    "Notes Generator": notes_generator.render,
    "Flashcard Generator": flashcard_generator.render,
}
