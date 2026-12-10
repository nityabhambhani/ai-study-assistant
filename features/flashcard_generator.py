"""Flashcard Generator feature module."""

import random
import re
import unicodedata
from typing import TypedDict

import streamlit as st

from core.llm_client import GeminiAPIError, generate_text
from features.ui_helpers import (
    generation_loading,
    render_empty_state,
    render_generation_error,
    render_intro_card,
    render_page_header,
)
from features.structured_output import extract_json_payload, has_near_duplicate
from prompts import build_flashcards_prompt


class Flashcard(TypedDict):
    concept: str
    question: str
    answer: str


def _normalize_card_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", normalized).split())


def parse_flashcard_response(
    response: str, expected_count: int | None = None
) -> list[Flashcard]:
    """Validate Gemini's JSON response before showing the flashcards."""
    if not isinstance(response, str) or not response.strip():
        raise ValueError("The flashcard response was empty or invalid.")

    payload = extract_json_payload(response, "flashcard")

    cards = payload.get("cards") if isinstance(payload, dict) else None
    if not isinstance(cards, list) or not cards:
        raise ValueError("Gemini did not return any flashcards.")

    parsed: list[Flashcard] = []
    seen_fronts: list[str] = []
    seen_concepts: list[str] = []
    for index, card in enumerate(cards, start=1):
        if not isinstance(card, dict):
            raise ValueError(f"Flashcard {index} has an invalid format.")
        front = card.get("front", card.get("question"))
        back = card.get("back", card.get("answer"))
        if (
            not isinstance(card.get("concept"), str)
            or not card["concept"].strip()
            or not isinstance(front, str)
            or not front.strip()
            or not isinstance(back, str)
            or not back.strip()
        ):
            raise ValueError(f"Flashcard {index} has an invalid format.")

        concept = card["concept"].strip()
        question = front.strip()
        answer = back.strip()
        normalized_concept = _normalize_card_text(concept)
        normalized_front = _normalize_card_text(question)
        if (
            has_near_duplicate(normalized_concept, seen_concepts)
            or has_near_duplicate(normalized_front, seen_fronts)
        ):
            raise ValueError(f"Flashcard {index} repeats an earlier concept or front.")
        seen_concepts.append(normalized_concept)
        seen_fronts.append(normalized_front)
        parsed.append({"concept": concept, "question": question, "answer": answer})

    if expected_count is not None and len(parsed) != expected_count:
        raise ValueError(
            f"Gemini returned {len(parsed)} flashcards; {expected_count} were requested."
        )
    return parsed


def shuffle_flashcards(
    cards: list[Flashcard], rng: random.Random | None = None
) -> list[Flashcard]:
    """Return a shuffled copy of a deck without changing its cards."""
    shuffled = list(cards)
    (rng or random.SystemRandom()).shuffle(shuffled)
    return shuffled


def _generate_current_flashcards() -> bool:
    """Generate a fresh deck using the current form values."""
    topic = st.session_state.get("flashcard_topic_input", "").strip()
    if not topic:
        st.warning("Please enter a topic to create flashcards.")
        return False

    study_material = st.session_state.get("flashcard_material_input", "").strip()
    card_count = st.session_state.get("flashcard_count_input", 5)
    card_style = st.session_state.get(
        "flashcard_style_input", "Question & Answer"
    )
    academic_level = st.session_state.get("flashcard_level_input", "School")
    difficulty = st.session_state.get("flashcard_difficulty_input", "Medium")

    try:
        with generation_loading("Creating your flashcards..."):
            response = generate_text(
                build_flashcards_prompt(
                    topic,
                    study_material,
                    card_count,
                    card_style,
                    academic_level,
                    difficulty,
                ),
                json_mode=True,
            )
            cards = parse_flashcard_response(response, expected_count=card_count)
            if card_style in {"Definition", "Concept Explanation"}:
                for card in cards:
                    card["question"] = card["concept"]
            st.session_state["flashcards"] = cards
            st.session_state["flashcard_style"] = card_style
            st.session_state["flashcard_index"] = 0
            st.session_state["flashcard_flipped"] = False
        return True
    except (GeminiAPIError, ValueError) as error:
        render_generation_error(error)
        return False


def _render_flashcard(cards: list[Flashcard]) -> None:
    index = max(0, min(st.session_state.get("flashcard_index", 0), len(cards) - 1))
    st.session_state["flashcard_index"] = index
    flipped = st.session_state.get("flashcard_flipped", False)
    card = cards[index]
    card_style = st.session_state.get("flashcard_style", "Question & Answer")
    front_label, back_label = {
        "Question & Answer": ("QUESTION", "ANSWER"),
        "Definition": ("TERM", "DEFINITION"),
        "Concept Explanation": ("CONCEPT", "EXPLANATION"),
    }.get(card_style, ("QUESTION", "ANSWER"))

    with st.container(border=True, key="flashcard-card"):
        with st.container(key="flashcard-card-header"):
            st.caption(f"Card {index + 1} of {len(cards)}")
            if card_style == "Question & Answer":
                st.caption(card["concept"])
        st.progress((index + 1) / len(cards))
        with st.container(key="flashcard-question"):
            st.caption(front_label)
            st.markdown(f"### {card['question']}")
        if flipped:
            with st.container(border=True, key="flashcard-answer"):
                st.caption(back_label)
                st.markdown(card["answer"])

    with st.container(key="flashcard-controls"):
        previous_col, flip_col, next_col = st.columns(3, gap="small")
        with previous_col:
            if st.button(
                "Previous",
                key="flashcard_previous",
                disabled=index == 0,
                width="stretch",
            ):
                st.session_state["flashcard_index"] = index - 1
                st.session_state["flashcard_flipped"] = False
                st.rerun()
        with flip_col:
            flip_label = "Hide Answer" if flipped else "Reveal Answer"
            if st.button(
                flip_label,
                key="flashcard_flip",
                type="primary",
                width="stretch",
            ):
                st.session_state["flashcard_flipped"] = not flipped
                st.rerun()
        with next_col:
            if st.button(
                "Next",
                key="flashcard_next",
                disabled=index == len(cards) - 1,
                width="stretch",
            ):
                st.session_state["flashcard_index"] = index + 1
                st.session_state["flashcard_flipped"] = False
                st.rerun()

    with st.container(key="flashcard-actions"):
        shuffle_col, restart_col, new_col = st.columns(3, gap="small")
        with shuffle_col:
            if st.button("Shuffle", key="flashcard_shuffle", width="stretch"):
                st.session_state["flashcards"] = shuffle_flashcards(cards)
                st.session_state["flashcard_index"] = 0
                st.session_state["flashcard_flipped"] = False
                st.rerun()
        with restart_col:
            if st.button("Restart", key="flashcard_restart", width="stretch"):
                st.session_state["flashcard_index"] = 0
                st.session_state["flashcard_flipped"] = False
                st.rerun()
        with new_col:
            if st.button(
                "New Flashcards",
                key="flashcard_new_set",
                width="stretch",
            ):
                if _generate_current_flashcards():
                    st.rerun()


def render() -> None:
    """Render the Flashcard Generator user interface."""
    render_page_header(
        "🃏",
        "Flashcard Generator",
        "Practice active recall with clear questions, useful answers, and flexible review.",
    )

    with render_intro_card(
        "Build your flashcard set",
        "Choose a level and review style, with optional study material as a guide.",
    ):
        with st.form("flashcard_form"):
            st.text_input(
                "Topic",
                placeholder="e.g., HTTP status codes or Python lists",
                key="flashcard_topic_input",
            )
            st.text_area(
                "Study material (optional)",
                placeholder="Paste notes or source material to guide the cards...",
                height=110,
                key="flashcard_material_input",
            )
            level_col, difficulty_col, count_col = st.columns(3)
            with level_col:
                st.selectbox(
                    "Academic Level",
                    ["School", "Undergraduate", "Advanced"],
                    key="flashcard_level_input",
                )
            with difficulty_col:
                st.selectbox(
                    "Difficulty",
                    ["Easy", "Medium", "Hard"],
                    key="flashcard_difficulty_input",
                )
            with count_col:
                st.slider(
                    "Number of cards",
                    min_value=3,
                    max_value=20,
                    value=5,
                    key="flashcard_count_input",
                )
            st.selectbox(
                "Card style",
                ["Question & Answer", "Definition", "Concept Explanation"],
                key="flashcard_style_input",
            )
            submitted = st.form_submit_button(
                "Generate Flashcards",
                type="primary",
                width="stretch",
                key="flashcard_generate",
            )

    if submitted:
        _generate_current_flashcards()

    cards = st.session_state.get("flashcards")
    if cards:
        _render_flashcard(cards)
    else:
        render_empty_state(
            "Your flashcards will appear here",
            "Choose a topic above to create a deck for active recall.",
        )
