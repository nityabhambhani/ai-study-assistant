"""Quiz Generator feature module."""

import random
from typing import TypedDict

import streamlit as st

from core.llm_client import GeminiAPIError, generate_text
from features.ui_helpers import (
    generation_loading,
    render_generation_error,
    render_intro_card,
    render_page_header,
)
from features.structured_output import extract_json_payload, has_near_duplicate
from prompts import build_quiz_prompt


class QuizQuestion(TypedDict):
    question: str
    concept: str
    options: list[str]
    correct_answer: str
    explanation: str


def correct_answer_index(question: QuizQuestion) -> int:
    """Return the option index represented by the validated answer letter."""
    return ord(question["correct_answer"]) - ord("A")


def randomize_quiz_options(
    questions: list[QuizQuestion], rng: random.Random | None = None
) -> list[QuizQuestion]:
    """Shuffle each question while balancing correct answers across A-D."""
    if not questions:
        return []

    randomizer = rng or random.SystemRandom()
    answer_positions = list(range(4)) * ((len(questions) + 3) // 4)
    answer_positions = answer_positions[: len(questions)]
    randomizer.shuffle(answer_positions)

    randomized: list[QuizQuestion] = []
    for question, new_correct_index in zip(questions, answer_positions):
        old_correct_index = correct_answer_index(question)
        correct_option = question["options"][old_correct_index]
        distractors = [
            option
            for index, option in enumerate(question["options"])
            if index != old_correct_index
        ]
        randomizer.shuffle(distractors)
        options = list(distractors)
        options.insert(new_correct_index, correct_option)
        randomized.append(
            {
                "question": question["question"],
                "concept": question["concept"],
                "options": options,
                "correct_answer": "ABCD"[new_correct_index],
                "explanation": question["explanation"],
            }
        )
    return randomized


def unanswered_question_numbers(
    questions: list[QuizQuestion], answers: dict[int, int]
) -> list[int]:
    """Return unanswered question numbers using student-facing numbering."""
    return [
        index + 1
        for index in range(len(questions))
        if index not in answers
    ]


def score_quiz(questions: list[QuizQuestion], answers: dict[int, int]) -> int:
    """Score only the option indices recorded as selected by the student."""
    return sum(
        answers.get(index) == correct_answer_index(question)
        for index, question in enumerate(questions)
    )


def parse_quiz_response(
    response: str, expected_count: int | None = None
) -> list[QuizQuestion]:
    """Validate Gemini's JSON response before displaying it as an interactive quiz."""
    if not isinstance(response, str):
        raise ValueError("Gemini did not return a valid JSON quiz response.")
    payload = extract_json_payload(response, "quiz")
    questions = payload.get("questions") if isinstance(payload, dict) else None
    if not isinstance(questions, list) or not questions:
        raise ValueError("Gemini did not return a quiz with any questions.")

    parsed: list[QuizQuestion] = []
    seen_questions: list[str] = []
    for index, item in enumerate(questions, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Quiz question {index} is not a valid object.")
        question = item.get("question")
        concept = item.get("concept")
        options = item.get("options")
        correct_answer = item.get("correct_answer")
        explanation = item.get("explanation", "")
        if (
            not isinstance(question, str)
            or not question.strip()
            or not isinstance(concept, str)
            or not concept.strip()
            or not isinstance(options, list)
            or len(options) != 4
            or not all(isinstance(option, str) and option.strip() for option in options)
            or not isinstance(correct_answer, str)
            or correct_answer not in {"A", "B", "C", "D"}
            or not isinstance(explanation, str)
            or len(explanation.split()) < 8
        ):
            raise ValueError(f"Quiz question {index} has an invalid format.")
        normalized_options = {
            " ".join(option.split()).casefold() for option in options
        }
        if len(normalized_options) != 4:
            raise ValueError(f"Quiz question {index} has repeated answer options.")
        normalized_question = " ".join(question.split()).casefold()
        if has_near_duplicate(normalized_question, seen_questions):
            raise ValueError(
                f"Quiz question {index} repeats or closely matches an earlier question."
            )
        seen_questions.append(normalized_question)
        parsed.append(
            {
                "question": question.strip(),
                "concept": concept.strip(),
                "options": [option.strip() for option in options],
                "correct_answer": correct_answer,
                "explanation": explanation.strip(),
            }
        )
    if expected_count is not None and len(parsed) != expected_count:
        raise ValueError(
            f"Gemini returned {len(parsed)} questions; {expected_count} were requested."
        )
    return parsed


def _clear_answer_widget_state() -> None:
    for key in list(st.session_state.keys()):
        if key.startswith("quiz_answer_"):
            del st.session_state[key]


def _activate_quiz(
    questions: list[QuizQuestion],
    topic: str,
    education_level: str,
    difficulty: str,
) -> None:
    _clear_answer_widget_state()
    quiz_id = st.session_state.get("quiz_id", 0) + 1
    st.session_state["quiz_id"] = quiz_id
    st.session_state["quiz_questions"] = randomize_quiz_options(questions)
    st.session_state["quiz_answers"] = {}
    st.session_state["quiz_current_question"] = 0
    st.session_state["quiz_validation_message"] = ""
    st.session_state["quiz_topic"] = topic
    st.session_state["quiz_education_level"] = education_level
    st.session_state["quiz_difficulty"] = difficulty
    st.session_state["quiz_phase"] = "quiz"


def _save_quiz_answer(question_index: int, widget_key: str) -> None:
    answers = dict(st.session_state.get("quiz_answers", {}))
    selected_index = st.session_state.get(widget_key)
    if selected_index is None:
        answers.pop(question_index, None)
    else:
        answers[question_index] = selected_index
    st.session_state["quiz_answers"] = answers
    st.session_state["quiz_validation_message"] = ""


def _go_to_question(question_index: int) -> None:
    st.session_state["quiz_current_question"] = question_index
    st.session_state["quiz_validation_message"] = ""


def _submit_quiz() -> None:
    questions = st.session_state["quiz_questions"]
    answers = st.session_state.get("quiz_answers", {})
    unanswered = unanswered_question_numbers(questions, answers)
    if unanswered:
        st.session_state["quiz_validation_message"] = (
            f"Please answer all questions before submitting. "
            f"{len(unanswered)} question(s) still need an answer."
        )
        return

    st.session_state["quiz_score"] = score_quiz(questions, answers)
    st.session_state["quiz_phase"] = "results"
    st.session_state["quiz_validation_message"] = ""


def _retry_quiz() -> None:
    _activate_quiz(
        st.session_state["quiz_questions"],
        st.session_state["quiz_topic"],
        st.session_state["quiz_education_level"],
        st.session_state["quiz_difficulty"],
    )


def _return_to_setup() -> None:
    _clear_answer_widget_state()
    setup_values = {
        "quiz_topic_input": "quiz_topic",
        "quiz_level_input": "quiz_education_level",
        "quiz_difficulty_input": "quiz_difficulty",
    }
    for widget_key, quiz_key in setup_values.items():
        if quiz_key in st.session_state:
            st.session_state[widget_key] = st.session_state[quiz_key]
    if "quiz_count_input" not in st.session_state:
        st.session_state["quiz_count_input"] = len(
            st.session_state.get("quiz_questions", [])
        ) or 5

    for key in (
        "quiz_questions",
        "quiz_answers",
        "quiz_current_question",
        "quiz_score",
        "quiz_validation_message",
        "quiz_topic",
        "quiz_education_level",
        "quiz_difficulty",
    ):
        st.session_state.pop(key, None)
    st.session_state["quiz_phase"] = "setup"


def _render_setup() -> None:
    with render_intro_card(
        "Build your quiz",
        "Choose a topic and level. Review each answer after submitting.",
    ):
        with st.form("quiz_setup_form", clear_on_submit=False):
            topic = st.text_area(
                "Topic or study material",
                placeholder="For example: Python lists, cell division, or a class handout",
                height=100,
                key="quiz_topic_input",
            )
            level_col, difficulty_col, count_col = st.columns(3, gap="medium")
            with level_col:
                education_level = st.selectbox(
                    "Academic Level",
                    ["School", "Undergraduate", "Advanced"],
                    key="quiz_level_input",
                )
            with difficulty_col:
                difficulty = st.selectbox(
                    "Difficulty",
                    ["Easy", "Medium", "Hard"],
                    key="quiz_difficulty_input",
                )
            with count_col:
                question_count = st.slider(
                    "Number of questions",
                    min_value=3,
                    max_value=15,
                    value=5,
                    key="quiz_count_input",
                )
            submitted = st.form_submit_button(
                "Generate Quiz",
                type="primary",
                width="stretch",
            )

    if not submitted:
        return
    if not topic.strip():
        st.warning("Add a topic or study material to get started.")
        return

    try:
        with generation_loading("Building your quiz..."):
            response = generate_text(
                build_quiz_prompt(
                    topic.strip(),
                    question_count,
                    difficulty,
                    True,
                    education_level=education_level,
                ),
                json_mode=True,
                request_timeout_seconds=120,
                retry_attempts=2,
            )
            questions = parse_quiz_response(response, expected_count=question_count)
    except (GeminiAPIError, ValueError) as error:
        render_generation_error(
            f"We couldn't generate your quiz. Please try again. Details: {error}"
        )
        return

    _activate_quiz(questions, topic.strip(), education_level, difficulty)
    st.rerun()


def _render_quiz() -> None:
    questions = st.session_state["quiz_questions"]
    question_index = st.session_state["quiz_current_question"]
    question_count = len(questions)
    question = questions[question_index]
    answers = st.session_state.get("quiz_answers", {})
    quiz_id = st.session_state["quiz_id"]
    widget_key = f"quiz_answer_{quiz_id}_{question_index}"

    st.caption(
        f"{st.session_state['quiz_topic']}  ·  "
        f"{st.session_state['quiz_education_level']}  ·  "
        f"{st.session_state['quiz_difficulty']}"
    )
    st.progress(
        (question_index + 1) / question_count,
        text=f"Question {question_index + 1} of {question_count}",
    )

    with st.container(border=True, key="quiz-question-card"):
        st.caption(f"Concept: {question['concept']}")
        st.markdown(f"### {question['question']}")
        selected_index = answers.get(question_index)
        if selected_index not in range(4):
            selected_index = None
        st.radio(
            "Choose one answer",
            options=range(4),
            index=selected_index,
            format_func=lambda option_index: (
                f"{'ABCD'[option_index]}. {question['options'][option_index]}"
            ),
            key=widget_key,
            on_change=_save_quiz_answer,
            args=(question_index, widget_key),
            label_visibility="collapsed",
            width="stretch",
        )
        if selected_index is not None:
            st.caption(
                f"Selected: {'ABCD'[selected_index]}. "
                f"{question['options'][selected_index]}"
            )

    previous_col, next_col = st.columns(2, gap="medium")
    with previous_col:
        st.button(
            "← Previous",
            key="quiz_previous",
            disabled=question_index == 0,
            on_click=_go_to_question,
            args=(question_index - 1,),
            width="stretch",
        )
    if question_index < question_count - 1:
        with next_col:
            st.button(
                "Next →",
                key="quiz_next",
                on_click=_go_to_question,
                args=(question_index + 1,),
                type="primary",
                width="stretch",
            )
    else:
        with next_col:
            st.button(
                "Submit Quiz",
                key="quiz_submit",
                on_click=_submit_quiz,
                type="primary",
                width="stretch",
            )

    validation_message = st.session_state.get("quiz_validation_message")
    if validation_message:
        st.warning(validation_message)


def _render_results() -> None:
    questions = st.session_state["quiz_questions"]
    answers = st.session_state["quiz_answers"]
    score = st.session_state["quiz_score"]
    question_count = len(questions)

    st.markdown("### Quiz results")
    st.metric("Your score", f"{score} / {question_count}")
    st.progress(score / question_count, text=f"{score} of {question_count} correct")
    if score == question_count:
        st.caption("Excellent work. You got every question right.")
    elif score == 0:
        st.caption("Review the explanations, then try again.")
    else:
        st.caption("Review the questions below to see what to practice next.")

    missed_concepts: list[str] = []
    for index, question in enumerate(questions):
        correct_index = correct_answer_index(question)
        selected_index = answers[index]
        with st.container(border=True, key=f"quiz-result-card-{index}"):
            st.caption(f"Question {index + 1} · {question['concept']}")
            st.markdown(f"**{question['question']}**")
            if selected_index == correct_index:
                st.markdown(
                    f"**Correct:** {'ABCD'[correct_index]}. "
                    f"{question['options'][correct_index]}"
                )
            else:
                st.markdown(
                    f"**Your answer:** {'ABCD'[selected_index]}. "
                    f"{question['options'][selected_index]}"
                )
                st.markdown(
                    f"**Correct answer:** {'ABCD'[correct_index]}. "
                    f"{question['options'][correct_index]}"
                )
                if question["concept"] not in missed_concepts:
                    missed_concepts.append(question["concept"])
            st.write(question["explanation"])

    if missed_concepts:
        st.markdown("#### Topics to practice")
        st.write(", ".join(missed_concepts))
    else:
        st.caption("No topics flagged for extra practice.")

    retry_col, new_quiz_col = st.columns(2, gap="medium")
    with retry_col:
        st.button(
            "Retry Quiz",
            key="quiz_retry",
            on_click=_retry_quiz,
            width="stretch",
        )
    with new_quiz_col:
        st.button(
            "Generate New Quiz",
            key="quiz_new",
            on_click=_return_to_setup,
            type="primary",
            width="stretch",
        )


def render() -> None:
    """Render the Quiz Generator user interface."""
    render_page_header(
        "📝",
        "Quiz Generator",
        "Practice with clear questions, track your progress, and learn from every answer.",
    )

    phase = st.session_state.get("quiz_phase", "setup")
    if phase == "setup":
        _render_setup()
        return
    elif phase == "quiz":
        _render_quiz()
    elif phase == "results":
        _render_results()
    else:
        _return_to_setup()
        _render_setup()
