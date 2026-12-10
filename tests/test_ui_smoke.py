"""Smoke tests for the Streamlit UI pages using Streamlit AppTest."""

from pathlib import Path
import json
import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from core.llm_client import GeminiAPIError
from features.quiz_generator import correct_answer_index

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def make_quiz_response(question_count: int = 3) -> str:
    question_texts = (
        "Which choice best explains idea 1?",
        "How would you apply idea 2 in a simple case?",
        "What result follows when idea 3 is used?",
    )
    return json.dumps(
        {
            "questions": [
                {
                    "question": question_texts[(index - 1) % len(question_texts)],
                    "concept": f"Concept {index}",
                    "options": [
                        f"Choice {index} A",
                        f"Choice {index} B",
                        f"Choice {index} C",
                        f"Choice {index} D",
                    ],
                    "correct_answer": "B",
                    "explanation": (
                        "Choice B is correct because it matches the idea in this example."
                    ),
                }
                for index in range(1, question_count + 1)
            ]
        }
    )


def make_notes_response(title: str = "HTTP request lifecycle") -> str:
    return json.dumps(
        {
            "title": title,
            "key_takeaways": [
                "A request asks a server for information or an action.",
                "A response carries the server's result.",
                "Status codes summarize the result.",
            ],
            "sections": [
                {
                    "heading": "Topic overview",
                    "content": "A client sends a request and a server sends a response.",
                },
                {
                    "heading": "Important concepts",
                    "content": "- Requests ask for information or an action.",
                },
            ],
            "additional_explanations": ["A response often includes a status code."],
            "source_limitations": "",
        }
    )


def make_flashcard_response(
    card_count: int = 5,
    prefix: str = "",
    style: str = "Question & Answer",
) -> str:
    return json.dumps(
        {
            "cards": [
                {
                    "concept": f"{prefix}Concept {index}",
                    "front": (
                        f"{prefix}Question {index}?"
                        if style == "Question & Answer"
                        else (
                            f"What is {prefix}Concept {index}?"
                            if style == "Definition"
                            else f"Explain {prefix}Concept {index}"
                        )
                    ),
                    "back": f"{prefix}Answer {index}.",
                }
                for index in range(1, card_count + 1)
            ]
        }
    )


def start_quiz(question_count: int = 3) -> AppTest:
    at = AppTest.from_file(APP_PATH).run()
    at.radio("nav_page").set_value("Quiz Generator").run()
    with patch(
        "features.quiz_generator.generate_text",
        return_value=make_quiz_response(question_count),
    ):
        at.text_area(key="quiz_topic_input").input("Python lists")
        at.slider(key="quiz_count_input").set_value(question_count)
        at.button[0].click().run()
    return at


def answer_all_questions(at: AppTest, correct: bool = True) -> None:
    quiz_id = at.session_state["quiz_id"]
    question_count = len(at.session_state["quiz_questions"])
    for index in range(question_count):
        question = at.session_state["quiz_questions"][index]
        selected_index = correct_answer_index(question)
        if not correct and index == 0:
            selected_index = (selected_index + 1) % 4
        at.radio(key=f"quiz_answer_{quiz_id}_{index}").set_value(
            selected_index
        ).run()
        if index < question_count - 1:
            at.button(key="quiz_next").click().run()


def start_flashcards(
    prefix: str = "", style: str = "Question & Answer"
) -> tuple[AppTest, Mock]:
    at = AppTest.from_file(APP_PATH).run()
    at.radio("nav_page").set_value("Flashcard Generator").run()
    with patch(
        "features.flashcard_generator.generate_text",
        return_value=make_flashcard_response(prefix=prefix),
    ) as generate:
        at.text_input(key="flashcard_topic_input").input("Python lists")
        at.text_area(key="flashcard_material_input").input(
            "Lists are ordered and mutable."
        )
        at.selectbox(key="flashcard_style_input").select(style)
        at.selectbox(key="flashcard_level_input").select("Undergraduate")
        at.selectbox(key="flashcard_difficulty_input").select("Medium")
        at.slider(key="flashcard_count_input").set_value(5)
        at.button(key="flashcard_generate").click().run()
    return at, generate


class StudyAssistantUITests(unittest.TestCase):
    """Verify that every page and interactive form renders without errors."""

    def test_study_pages_share_academic_level_field_and_options(self) -> None:
        pages = (
            ("AI Tutor", None),
            ("Quiz Generator", "quiz_level_input"),
            ("Notes Generator", "notes_level_input"),
            ("Flashcard Generator", "flashcard_level_input"),
        )
        expected_options = ["School", "Undergraduate", "Advanced"]

        for page, widget_key in pages:
            with self.subTest(page=page):
                at = AppTest.from_file(APP_PATH).run()
                at.radio("nav_page").set_value(page).run()
                level = (
                    at.selectbox[0]
                    if widget_key is None
                    else at.selectbox(key=widget_key)
                )
                self.assertEqual(level.label, "Academic Level")
                self.assertEqual(level.options, expected_options)

    def test_welcome_page_and_card_navigation(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.metric), 2)
        self.assertEqual(len(at.button), 4)

        at.button(key="open_AI Tutor").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.radio("nav_page").value, "AI Tutor")

    def test_ai_tutor_form(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("AI Tutor").run()

        at.button[0].click().run()
        self.assertEqual(len(at.warning), 1)

        response = json.dumps(
            {
                "explanation": "Recursion solves a problem using smaller versions of it.",
                "key_takeaways": [
                    "A recursive function calls itself.",
                    "A base case stops further calls.",
                    "Each step should reduce the problem.",
                ],
                "follow_up_questions": [
                    "What is the base case?",
                    "How does a recursive call reduce the problem?",
                    "What happens if there is no base case?",
                ],
            }
        )
        with patch(
            "features.tutor.generate_text",
            return_value=response,
        ) as generate:
            at.text_area[0].input("Recursion")
            at.selectbox[0].select("Undergraduate")
            at.selectbox[1].select("Detailed")
            at.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Recursion solves" in item.value for item in at.markdown))
        self.assertTrue(any("Key Takeaways" in item.value for item in at.markdown))
        self.assertTrue(
            any("Check Your Understanding" in item.value for item in at.markdown)
        )
        generate.assert_called_once()
        self.assertIn("Education level: Undergraduate", generate.call_args.args[0])
        self.assertIn("Explanation style: Detailed", generate.call_args.args[0])
        self.assertTrue(generate.call_args.kwargs["json_mode"])

    def test_ai_tutor_displays_gemini_errors(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("AI Tutor").run()

        with patch(
            "features.tutor.generate_text",
            side_effect=GeminiAPIError("Gemini request failed."),
        ):
            at.text_area[0].input("Gravity")
            at.button[0].click().run()

        self.assertFalse(at.exception)
        self.assertTrue(any("Gemini request failed." in error.value for error in at.error))

    def test_ai_tutor_displays_malformed_response_errors(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("AI Tutor").run()

        with patch(
            "features.tutor.generate_text",
            return_value='```json\n{"explanation":',
        ) as generate:
            at.text_area[0].input("Gravity")
            at.button[0].click().run()

        self.assertFalse(at.exception)
        generate.assert_called_once()
        self.assertTrue(any("not valid JSON" in error.value for error in at.error))

    def test_ai_tutor_preserves_previous_result_on_failed_regeneration(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("AI Tutor").run()

        first_response = json.dumps(
            {
                "explanation": (
                    "Photosynthesis turns light energy into chemical energy stored in sugars."
                ),
                "key_takeaways": [
                    "Plants use light to transfer energy.",
                    "Water and carbon dioxide are inputs.",
                    "Oxygen is released during the process.",
                ],
                "follow_up_questions": [
                    "Where does photosynthesis occur?",
                    "What are its main inputs?",
                    "What gas is released?",
                ],
            }
        )
        with patch("features.tutor.generate_text", return_value=first_response):
            at.text_area[0].input("Photosynthesis")
            at.button[0].click().run()

        with patch(
            "features.tutor.generate_text",
            side_effect=GeminiAPIError("The Gemini request timed out. Please try again."),
        ):
            at.text_area[0].input("Cellular respiration")
            at.button[0].click().run()

        self.assertFalse(at.exception)
        self.assertTrue(any("timed out" in error.value for error in at.error))
        self.assertIn("tutor_result", at.session_state)
        self.assertTrue(
            any("Photosynthesis turns light" in item.value for item in at.markdown)
        )

    def test_quiz_generator_starts_with_no_selected_answer(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Quiz Generator").run()

        with patch(
            "features.quiz_generator.generate_text",
            return_value=make_quiz_response(),
        ) as generate:
            at.text_area(key="quiz_topic_input").input("Python lists and tuples")
            at.selectbox[0].select("School")
            at.selectbox[1].select("Medium")
            at.slider(key="quiz_count_input").set_value(3)
            at.button[0].click().run()

        self.assertFalse(at.exception)
        quiz_id = at.session_state["quiz_id"]
        self.assertIsNone(at.radio(key=f"quiz_answer_{quiz_id}_0").value)
        self.assertEqual(at.session_state["quiz_answers"], {})
        self.assertFalse(any("Correct answer:" in item.value for item in at.markdown))
        self.assertIn(
            "School academic level at medium difficulty",
            generate.call_args.args[0],
        )
        self.assertIn("Use familiar situations", generate.call_args.args[0])
        self.assertTrue(generate.call_args.kwargs["json_mode"])
        self.assertEqual(generate.call_args.kwargs["request_timeout_seconds"], 120)
        self.assertEqual(generate.call_args.kwargs["retry_attempts"], 2)

    def test_quiz_navigation_retains_answers_after_reruns(self) -> None:
        at = start_quiz()
        quiz_id = at.session_state["quiz_id"]

        at.radio(key=f"quiz_answer_{quiz_id}_0").set_value(2).run()
        self.assertEqual(at.session_state["quiz_answers"], {0: 2})

        at.button(key="quiz_next").click().run()
        self.assertIsNone(at.radio(key=f"quiz_answer_{quiz_id}_1").value)
        at.button(key="quiz_previous").click().run()
        self.assertEqual(at.radio(key=f"quiz_answer_{quiz_id}_0").value, 2)
        self.assertEqual(at.session_state["quiz_answers"], {0: 2})

    def test_quiz_blocks_unanswered_submission_and_shows_results(self) -> None:
        at = start_quiz()
        quiz_id = at.session_state["quiz_id"]

        at.button(key="quiz_next").click().run()
        at.button(key="quiz_next").click().run()
        at.button(key="quiz_submit").click().run()
        self.assertEqual(at.session_state["quiz_phase"], "quiz")
        self.assertTrue(
            any("3 question(s) still need an answer" in warning.value for warning in at.warning)
        )

        for index in range(2, 0, -1):
            question = at.session_state["quiz_questions"][index]
            at.radio(key=f"quiz_answer_{quiz_id}_{index}").set_value(
                correct_answer_index(question)
            ).run()
            at.button(key="quiz_previous").click().run()
        question = at.session_state["quiz_questions"][0]
        wrong_index = (correct_answer_index(question) + 1) % 4
        at.radio(key=f"quiz_answer_{quiz_id}_0").set_value(wrong_index).run()
        at.button(key="quiz_next").click().run()
        at.button(key="quiz_next").click().run()
        at.button(key="quiz_submit").click().run()

        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["quiz_phase"], "results")
        self.assertEqual(at.metric[0].value, "2 / 3")
        self.assertTrue(
            any(
                "Topics to practice" in item.value
                for item in at.markdown
            )
        )
        self.assertTrue(any("Concept 1" in item.value for item in at.markdown))
        self.assertTrue(
            any("matches the idea in this example" in item.value for item in at.markdown)
        )

    def test_quiz_retry_and_new_quiz_clear_old_answers(self) -> None:
        at = start_quiz()
        original_quiz_id = at.session_state["quiz_id"]
        answer_all_questions(at)
        at.button(key="quiz_submit").click().run()
        self.assertEqual(at.session_state["quiz_phase"], "results")

        at.button(key="quiz_retry").click().run()
        retry_quiz_id = at.session_state["quiz_id"]
        self.assertGreater(retry_quiz_id, original_quiz_id)
        self.assertEqual(at.session_state["quiz_answers"], {})
        self.assertIsNone(at.radio(key=f"quiz_answer_{retry_quiz_id}_0").value)

        answer_all_questions(at)
        at.button(key="quiz_submit").click().run()
        at.button(key="quiz_new").click().run()
        self.assertEqual(at.session_state["quiz_phase"], "setup")
        self.assertFalse(any(key.startswith("quiz_answer_") for key in at.session_state))

        with patch(
            "features.quiz_generator.generate_text",
            return_value=make_quiz_response(),
        ):
            at.button[0].click().run()
        new_quiz_id = at.session_state["quiz_id"]
        self.assertGreater(new_quiz_id, retry_quiz_id)
        self.assertEqual(at.session_state["quiz_answers"], {})
        self.assertIsNone(at.radio(key=f"quiz_answer_{new_quiz_id}_0").value)

    def test_quiz_generator_handles_malformed_response(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Quiz Generator").run()

        with patch(
            "features.quiz_generator.generate_text",
            return_value='{"questions":',
        ):
            at.text_area[0].input("Python Programming")
            at.button[0].click().run()

        self.assertFalse(at.exception)
        self.assertTrue(at.error)

    def test_quiz_generator_displays_request_timeout_error(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Quiz Generator").run()

        with patch(
            "features.quiz_generator.generate_text",
            side_effect=GeminiAPIError("Gemini request failed: Request Timeout"),
        ):
            at.text_area[0].input("Python Programming")
            at.button[0].click().run()

        self.assertFalse(at.exception)
        self.assertTrue(
            any("Request Timeout" in error.value for error in at.error)
        )

    def test_notes_generator_requires_a_topic(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Notes Generator").run()

        at.button(key="notes_generate").click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Please enter a topic" in item.value for item in at.warning))

    def test_notes_generator_uses_structured_generation_and_copy_download_actions(
        self,
    ) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Notes Generator").run()

        with patch(
            "features.notes_generator.generate_text",
            return_value=make_notes_response(),
        ) as generate:
            at.text_input(key="notes_topic_input").input("HTTP request lifecycle")
            at.text_area(key="notes_material_input").input(
                "A client sends a request and a server sends a response."
            )
            at.selectbox(key="notes_level_input").select("Undergraduate")
            at.selectbox(key="notes_style_input").select("Detailed")
            at.selectbox(key="notes_length_input").select("Medium")
            at.button(key="notes_generate").click().run()

        self.assertFalse(at.exception)
        self.assertTrue(any("HTTP request lifecycle" in item.value for item in at.markdown))
        self.assertTrue(any("A client sends a request" in item.value for item in at.markdown))
        self.assertTrue(any("Key takeaways" in item.value for item in at.markdown))
        self.assertTrue(
            any("A request asks a server" in item.value for item in at.markdown)
        )
        generate.assert_called_once()
        self.assertTrue(generate.call_args.kwargs["json_mode"])
        prompt = generate.call_args.args[0]
        self.assertIn("Academic level: Undergraduate", prompt)
        self.assertIn("Notes style: Detailed", prompt)
        self.assertIn("Output length: Medium", prompt)
        self.assertIn("primary source", prompt)
        self.assertEqual(generate.call_args.kwargs["request_timeout_seconds"], 180)
        self.assertEqual(generate.call_args.kwargs["retry_attempts"], 2)
        self.assertEqual(generate.call_args.kwargs["total_timeout_seconds"], 185)
        self.assertTrue(at.code)
        self.assertTrue(any(item.label == "Download Markdown" for item in at.get("download_button")))
        self.assertTrue(any(item.label == "Download Text" for item in at.get("download_button")))

    def test_notes_regeneration_and_timeout_errors_are_handled(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Notes Generator").run()

        with patch(
            "features.notes_generator.generate_text",
            return_value=make_notes_response(),
        ):
            at.text_input(key="notes_topic_input").input("HTTP lifecycle")
            at.button(key="notes_generate").click().run()

        with patch(
            "features.notes_generator.generate_text",
            side_effect=GeminiAPIError("Gemini request failed: Request Timeout"),
        ) as generate:
            at.button(key="notes_regenerate").click().run()

        self.assertFalse(at.exception)
        generate.assert_called_once()
        self.assertTrue(any("timed out" in item.value for item in at.error))
        self.assertIn("notes_result", at.session_state)
        self.assertEqual(
            at.session_state["notes_result"]["title"], "HTTP request lifecycle"
        )
        self.assertTrue(any("HTTP request lifecycle" in item.value for item in at.markdown))

    def test_notes_regeneration_replaces_the_result_once(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Notes Generator").run()
        with patch(
            "features.notes_generator.generate_text",
            side_effect=[
                make_notes_response("First notes"),
                make_notes_response("Regenerated notes"),
            ],
        ) as generate:
            at.text_input(key="notes_topic_input").input("HTTP lifecycle")
            at.button(key="notes_generate").click().run()
            at.button(key="notes_regenerate").click().run()

        self.assertFalse(at.exception)
        self.assertEqual(generate.call_count, 2)
        self.assertEqual(at.session_state["notes_result"]["title"], "Regenerated notes")
        self.assertTrue(any("Regenerated notes" in item.value for item in at.markdown))

    def test_notes_start_new_session_clears_inputs_and_generated_notes(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Notes Generator").run()
        with patch(
            "features.notes_generator.generate_text",
            return_value=make_notes_response(),
        ):
            at.text_input(key="notes_topic_input").input("HTTP lifecycle")
            at.button(key="notes_generate").click().run()

        at.button(key="notes_new_session").click().run()
        self.assertNotIn("notes_result", at.session_state)
        self.assertEqual(at.text_input(key="notes_topic_input").value, "")
        self.assertEqual(at.text_area(key="notes_material_input").value, "")

    def test_notes_generator_handles_malformed_model_response(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Notes Generator").run()

        with patch(
            "features.notes_generator.generate_text",
            return_value='{"title":',
        ):
            at.text_input(key="notes_topic_input").input("Photosynthesis")
            at.button(key="notes_generate").click().run()

        self.assertFalse(at.exception)
        self.assertTrue(any("not valid JSON" in item.value for item in at.error))

    def test_flashcard_front_back_navigation_and_progress(self) -> None:
        at, generate = start_flashcards()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["flashcard_index"], 0)
        self.assertFalse(at.session_state["flashcard_flipped"])
        self.assertTrue(any("Card 1 of 5" in c.value for c in at.caption))
        self.assertTrue(any("Question 1?" in item.value for item in at.markdown))
        self.assertFalse(any("Answer 1." in item.value for item in at.markdown))
        self.assertTrue(any("Concept 1" in item.value for item in at.caption))
        self.assertEqual(at.button(key="flashcard_previous").label, "Previous")
        self.assertEqual(at.button(key="flashcard_flip").label, "Reveal Answer")
        self.assertEqual(at.button(key="flashcard_next").label, "Next")
        self.assertEqual(at.button(key="flashcard_shuffle").label, "Shuffle")
        self.assertEqual(at.button(key="flashcard_restart").label, "Restart")
        self.assertEqual(at.button(key="flashcard_new_set").label, "New Flashcards")
        prompt = generate.call_args.args[0]
        self.assertIn("Academic level: Undergraduate", prompt)
        self.assertIn("Connect important ideas", prompt)
        self.assertIn("Difficulty: Medium", prompt)
        self.assertIn("primary source", prompt)
        self.assertTrue(generate.call_args.kwargs["json_mode"])

        at.button(key="flashcard_flip").click().run()
        self.assertFalse(at.exception)
        self.assertTrue(at.session_state["flashcard_flipped"])
        self.assertTrue(any("Question 1?" in item.value for item in at.markdown))
        self.assertTrue(any("Answer 1." in item.value for item in at.markdown))

        at.button(key="flashcard_next").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["flashcard_index"], 1)
        self.assertFalse(at.session_state["flashcard_flipped"])
        self.assertTrue(any("Card 2 of 5" in c.value for c in at.caption))
        self.assertTrue(any("Question 2?" in item.value for item in at.markdown))
        self.assertFalse(any("Answer 2." in item.value for item in at.markdown))

        at.button(key="flashcard_previous").click().run()
        self.assertEqual(at.session_state["flashcard_index"], 0)
        self.assertTrue(any("Card 1 of 5" in c.value for c in at.caption))

    def test_flashcard_styles_render_style_specific_front_and_back(self) -> None:
        cases = (
            ("Question & Answer", "QUESTION", "ANSWER", "Question 1?"),
            ("Definition", "TERM", "DEFINITION", "Concept 1"),
            ("Concept Explanation", "CONCEPT", "EXPLANATION", "Concept 1"),
        )
        for style, front_label, back_label, front_text in cases:
            with self.subTest(style=style):
                at, generate = start_flashcards(style=style)
                self.assertFalse(at.exception)
                self.assertEqual(at.session_state["flashcard_style"], style)
                self.assertTrue(any(front_text in item.value for item in at.markdown))
                self.assertFalse(any("Answer 1." in item.value for item in at.markdown))
                self.assertTrue(any(front_label in item.value for item in at.caption))
                self.assertIn(f"in the {style} style", generate.call_args.args[0])

                if style == "Definition":
                    self.assertFalse(
                        any("Question 1?" in item.value for item in at.markdown)
                    )

                at.button(key="flashcard_flip").click().run()
                self.assertTrue(any(front_text in item.value for item in at.markdown))
                self.assertTrue(any("Answer 1." in item.value for item in at.markdown))
                self.assertTrue(any(back_label in item.value for item in at.caption))

    def test_flashcard_shuffle_restart_and_fresh_generation_reset_state(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Flashcard Generator").run()
        with patch(
            "features.flashcard_generator.generate_text",
            side_effect=[
                make_flashcard_response(prefix="First "),
                make_flashcard_response(prefix="Second "),
            ],
        ) as generate:
            at.text_input(key="flashcard_topic_input").input("Python lists")
            at.slider(key="flashcard_count_input").set_value(5)
            at.button(key="flashcard_generate").click().run()

            at.button(key="flashcard_next").click().run()
            at.button(key="flashcard_flip").click().run()
            at.button(key="flashcard_restart").click().run()
            self.assertEqual(at.session_state["flashcard_index"], 0)
            self.assertFalse(at.session_state["flashcard_flipped"])

            at.button(key="flashcard_next").click().run()
            at.button(key="flashcard_flip").click().run()
            at.button(key="flashcard_shuffle").click().run()
            self.assertEqual(at.session_state["flashcard_index"], 0)
            self.assertFalse(at.session_state["flashcard_flipped"])
            self.assertCountEqual(
                [card["concept"] for card in at.session_state["flashcards"]],
                [f"First Concept {index}" for index in range(1, 6)],
            )

            at.button(key="flashcard_new_set").click().run()
            self.assertEqual(at.session_state["flashcard_index"], 0)
            self.assertFalse(at.session_state["flashcard_flipped"])
            self.assertTrue(
                all(
                    card["concept"].startswith("Second ")
                    for card in at.session_state["flashcards"]
                )
            )
            self.assertTrue(any("Second Question 1?" in item.value for item in at.markdown))

        self.assertEqual(generate.call_count, 2)

    def test_flashcard_generator_handles_empty_input_and_timeout(self) -> None:
        at = AppTest.from_file(APP_PATH).run()
        at.radio("nav_page").set_value("Flashcard Generator").run()
        at.button(key="flashcard_generate").click().run()
        self.assertTrue(any("Please enter a topic" in item.value for item in at.warning))

        with patch(
            "features.flashcard_generator.generate_text",
            side_effect=GeminiAPIError("Gemini request failed: Request Timeout"),
        ) as generate:
            at.text_input(key="flashcard_topic_input").input("Photosynthesis")
            at.button(key="flashcard_generate").click().run()

        self.assertFalse(at.exception)
        generate.assert_called_once()
        self.assertTrue(any("Request Timeout" in item.value for item in at.error))
        self.assertNotIn("flashcards", at.session_state)

    def test_flashcard_generator_preserves_previous_deck_on_failed_regeneration(
        self,
    ) -> None:
        at, _ = start_flashcards(prefix="Saved ")
        at.button(key="flashcard_next").click().run()
        at.button(key="flashcard_flip").click().run()

        with patch(
            "features.flashcard_generator.generate_text",
            side_effect=GeminiAPIError("The Gemini request timed out. Please try again."),
        ) as generate:
            at.button(key="flashcard_new_set").click().run()

        self.assertFalse(at.exception)
        generate.assert_called_once()
        self.assertTrue(any("timed out" in item.value for item in at.error))
        self.assertIn("flashcards", at.session_state)
        self.assertEqual(at.session_state["flashcard_index"], 1)
        self.assertTrue(at.session_state["flashcard_flipped"])
        self.assertTrue(any("Saved Answer 2." in item.value for item in at.markdown))

if __name__ == "__main__":
    unittest.main()
