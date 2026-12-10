"""AI Tutor feature module."""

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
from prompts import build_tutor_prompt


class TutorResponse(TypedDict):
    explanation: str
    key_takeaways: list[str]
    follow_up_questions: list[str]


def parse_tutor_response(response: str) -> TutorResponse:
    """Validate the structured tutor response before displaying it."""
    payload = extract_json_payload(response, "tutor")
    if not isinstance(payload, dict):
        raise ValueError("Gemini did not return a valid tutor response.")

    explanation = payload.get("explanation")
    key_takeaways = payload.get("key_takeaways")
    follow_up_questions = payload.get("follow_up_questions")
    if not isinstance(explanation, str) or len(explanation.split()) < 8:
        raise ValueError("Gemini returned an empty or incomplete explanation.")
    if (
        not isinstance(key_takeaways, list)
        or not 3 <= len(key_takeaways) <= 5
        or not all(isinstance(item, str) and item.strip() for item in key_takeaways)
    ):
        raise ValueError("Gemini must return three to five valid key takeaways.")
    if any(
        has_near_duplicate(takeaway, key_takeaways[:index])
        for index, takeaway in enumerate(key_takeaways)
    ):
        raise ValueError("Gemini returned repeated key takeaways.")
    if (
        not isinstance(follow_up_questions, list)
        or len(follow_up_questions) != 3
        or not all(
            isinstance(question, str) and question.strip()
            for question in follow_up_questions
        )
    ):
        raise ValueError("Gemini must return exactly three follow-up questions.")
    if any(
        has_near_duplicate(question, follow_up_questions[:index])
        for index, question in enumerate(follow_up_questions)
    ):
        raise ValueError("Gemini returned repeated follow-up questions.")

    return {
        "explanation": explanation.strip(),
        "key_takeaways": [item.strip() for item in key_takeaways],
        "follow_up_questions": [question.strip() for question in follow_up_questions],
    }


def render() -> None:
    """Render the AI Tutor user interface."""
    render_page_header(
        "🧑‍🏫",
        "AI Tutor",
        "Explore any academic topic with a tailored explanation and understanding checks.",
    )

    with render_intro_card(
        "Prepare your explanation",
        "Choose a level and style to tailor the explanation to your studies.",
    ):
        with st.form("tutor_form"):
            topic = st.text_area(
                "Academic Topic",
                placeholder="e.g., Photosynthesis, the Pythagorean theorem, or natural selection",
                height=100,
            )
            col1, col2 = st.columns(2)
            with col1:
                education_level = st.selectbox(
                    "Academic Level", ["School", "Undergraduate", "Advanced"]
                )
            with col2:
                explanation_style = st.selectbox(
                    "Explanation Style", ["Simple", "Detailed", "Example-based"]
                )

            submitted = st.form_submit_button(
                "Explain Topic", type="primary", width="stretch"
            )

    if submitted:
        if not topic.strip():
            st.warning("Please enter an academic topic first.")
        else:
            try:
                with generation_loading("Your tutor is preparing an explanation..."):
                    response = generate_text(
                        build_tutor_prompt(
                            topic.strip(), education_level, explanation_style
                        ),
                        json_mode=True,
                    )
                    st.session_state["tutor_result"] = parse_tutor_response(response)
            except (GeminiAPIError, ValueError) as error:
                render_generation_error(error)

    result = st.session_state.get("tutor_result")
    if result:
        with st.container(border=True, key="study-result-card"):
            st.markdown("### Explanation")
            st.markdown(result["explanation"])
            st.markdown("### Key Takeaways")
            for takeaway in result["key_takeaways"]:
                st.markdown(f"- {takeaway}")
            st.markdown("### Check Your Understanding")
            for index, question in enumerate(result["follow_up_questions"], start=1):
                st.markdown(f"{index}. {question}")
    else:
        render_empty_state(
            "Your explanation will appear here",
            "Enter a topic above to begin your study session.",
        )
