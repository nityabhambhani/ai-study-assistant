"""Focused tests for Gemini requests, structured output, and prompt builders."""

import json
import os
import random
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import Mock, patch

import httpx2 as httpx
from google.genai import _interactions_errors, types
from streamlit.errors import StreamlitSecretNotFoundError

from config.settings import GeminiAPIKeyLookupError, get_gemini_api_key
from core.llm_client import (
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT_SECONDS,
    RETRY_INITIAL_DELAY_SECONDS,
    RETRY_MAX_DELAY_SECONDS,
    TRANSIENT_HTTP_STATUS_CODES,
    GeminiAPIError,
    _retry_delay_seconds,
    generate_text,
)
from features.flashcard_generator import parse_flashcard_response, shuffle_flashcards
from features.notes_generator import notes_to_markdown, parse_notes_response
from features.quiz_generator import (
    correct_answer_index,
    parse_quiz_response,
    randomize_quiz_options,
    score_quiz,
    unanswered_question_numbers,
)
from features.tutor import parse_tutor_response
from prompts import (
    build_flashcards_prompt,
    build_notes_prompt,
    build_quiz_prompt,
    build_tutor_prompt,
)


class SettingsTests(unittest.TestCase):
    def test_get_gemini_api_key_prefers_environment_variable(self) -> None:
        fake_secrets = {"GEMINI_API_KEY": "secret-fallback-key"}
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "  env-test-key  "}, clear=False),
            patch("streamlit.secrets", fake_secrets),
        ):
            self.assertEqual(get_gemini_api_key(), "env-test-key")

    def test_get_gemini_api_key_falls_back_to_streamlit_secrets(self) -> None:
        fake_secrets = {"GEMINI_API_KEY": "  st-secrets-key  "}
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False),
            patch("streamlit.secrets", fake_secrets),
        ):
            self.assertEqual(get_gemini_api_key(), "st-secrets-key")

    def test_get_gemini_api_key_ignores_placeholder_and_missing_secrets(self) -> None:
        missing_secrets = Mock()
        missing_secrets.get.side_effect = StreamlitSecretNotFoundError("no secrets")
        with (
            patch.dict(
                os.environ, {"GEMINI_API_KEY": "your_gemini_api_key_here"}, clear=False
            ),
            patch("streamlit.secrets", missing_secrets),
        ):
            self.assertIsNone(get_gemini_api_key())

        placeholder_secrets = {"GEMINI_API_KEY": "your_gemini_api_key_here"}
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False),
            patch("streamlit.secrets", placeholder_secrets),
        ):
            self.assertIsNone(get_gemini_api_key())

    def test_get_gemini_api_key_surfaces_unexpected_secret_lookup_errors(self) -> None:
        broken_secrets = Mock()
        broken_secrets.get.side_effect = RuntimeError("secret backend failed")
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False),
            patch("streamlit.secrets", broken_secrets),
        ):
            with self.assertRaisesRegex(
                GeminiAPIKeyLookupError, "Unable to read GEMINI_API_KEY"
            ):
                get_gemini_api_key()


class GeminiClientTests(unittest.TestCase):
    def test_generate_text_uses_json_mode_defaults_and_closes_client(self) -> None:
        client = Mock()
        client.interactions.create.return_value = Mock(
            status="completed", errors=None, output_text='  {"ok": true}  '
        )
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=client) as client_factory,
        ):
            result = generate_text("Make JSON", json_mode=True)

        self.assertEqual(result, '{"ok": true}')
        options = client_factory.call_args.kwargs["http_options"]
        self.assertEqual(options.retry_options.attempts, 1)
        self.assertEqual(
            options.retry_options.http_status_codes, TRANSIENT_HTTP_STATUS_CODES
        )
        client.interactions.create.assert_called_once_with(
            api_version="v1beta",
            model=DEFAULT_MODEL,
            input="Make JSON",
            generation_config={"temperature": 0.3},
            response_format={"type": "text", "mime_type": "application/json"},
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
        client.close.assert_called_once()

    def test_generate_text_requires_an_api_key(self) -> None:
        with (
            patch("core.llm_client.get_gemini_api_key", return_value=None),
            patch("core.llm_client.genai.Client") as client_factory,
        ):
            with self.assertRaisesRegex(GeminiAPIError, "GEMINI_API_KEY"):
                generate_text("Explain photosynthesis")

        client_factory.assert_not_called()

    def test_generate_text_surfaces_secret_lookup_failure(self) -> None:
        with (
            patch(
                "core.llm_client.get_gemini_api_key",
                side_effect=GeminiAPIKeyLookupError(
                    "Unable to read GEMINI_API_KEY from Streamlit secrets."
                ),
            ),
            patch("core.llm_client.genai.Client") as client_factory,
        ):
            with self.assertRaisesRegex(
                GeminiAPIError, "Unable to read GEMINI_API_KEY"
            ):
                generate_text("Explain photosynthesis")

        client_factory.assert_not_called()

    def test_generate_text_validates_prompt_timeout_and_retry_bounds(self) -> None:
        with self.assertRaisesRegex(ValueError, "Prompt must not be empty"):
            generate_text("   ")

        with patch("core.llm_client.get_gemini_api_key", return_value="test-key"):
            with self.assertRaisesRegex(ValueError, "greater than zero"):
                generate_text("Topic", request_timeout_seconds=0)
            with self.assertRaisesRegex(ValueError, "between 1 and 2"):
                generate_text("Topic", retry_attempts=3)
            with self.assertRaisesRegex(ValueError, "between 1 and 2"):
                generate_text("Topic", retry_attempts=0)

    def test_generate_text_wraps_unexpected_failures_without_leaking_raw_details(self) -> None:
        client = Mock()
        client.interactions.create.side_effect = RuntimeError(
            "secret-internal-token-12345"
        )
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=client),
        ):
            with self.assertRaises(GeminiAPIError) as ctx:
                generate_text("Explain photosynthesis")

        self.assertNotIn("secret-internal-token-12345", str(ctx.exception))
        self.assertIn("could not complete", str(ctx.exception))
        client.close.assert_called_once()

    def test_generate_text_applies_interactions_timeout_and_limited_retries(self) -> None:
        client = Mock()
        client.interactions.create.return_value = Mock(
            status="completed", errors=None, output_text='{"questions":[]}'
        )
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=client) as client_factory,
        ):
            result = generate_text(
                "Make quiz JSON",
                json_mode=True,
                request_timeout_seconds=120,
                retry_attempts=2,
            )

        self.assertEqual(result, '{"questions":[]}')
        client_factory.assert_called_once()
        options = client_factory.call_args.kwargs["http_options"]
        self.assertEqual(options.retry_options.attempts, 1)
        self.assertEqual(
            options.retry_options.http_status_codes, TRANSIENT_HTTP_STATUS_CODES
        )
        client.interactions.create.assert_called_once_with(
            api_version="v1beta",
            model=DEFAULT_MODEL,
            input="Make quiz JSON",
            generation_config={"temperature": 0.3},
            response_format={"type": "text", "mime_type": "application/json"},
            timeout=120,
        )
        client.close.assert_called_once()

    def test_generate_text_applies_notes_timeout_and_one_retry(self) -> None:
        client = Mock()
        client.interactions.create.return_value = Mock(
            status="completed", errors=None, output_text='{"cards":[]}'
        )
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=client) as client_factory,
        ):
            result = generate_text(
                "Make notes JSON",
                json_mode=True,
                request_timeout_seconds=180,
                retry_attempts=2,
                total_timeout_seconds=185,
            )

        self.assertEqual(result, '{"cards":[]}')
        self.assertEqual(
            client_factory.call_args.kwargs["http_options"].retry_options.attempts,
            1,
        )
        client.interactions.create.assert_called_once()
        self.assertEqual(
            client.interactions.create.call_args.kwargs["timeout"],
            180,
        )
        client.close.assert_called_once()

    def test_generate_text_maps_timeout_network_rate_limit_and_auth_errors(self) -> None:
        request = httpx.Request("POST", "https://example.invalid/interactions")
        cases = [
            (TimeoutError("raw timeout detail"), "timed out", "raw timeout detail", 1),
            (
                _interactions_errors.APITimeoutError(request=request),
                "timed out",
                "example.invalid",
                1,
            ),
            (
                _interactions_errors.APIConnectionError(
                    message="raw connection failure", request=request
                ),
                "network error",
                "raw connection failure",
                1,
            ),
            (
                _interactions_errors.RateLimitError(
                    "raw 429 payload",
                    response=httpx.Response(429, request=request),
                    body=None,
                ),
                "rate limit",
                "raw 429 payload",
                2,
            ),
            (
                _interactions_errors.AuthenticationError(
                    "invalid key AIzaFake123",
                    response=httpx.Response(401, request=request),
                    body=None,
                ),
                "authentication failed",
                "AIzaFake123",
                1,
            ),
            (
                _interactions_errors.PermissionDeniedError(
                    "permission denied project-secret",
                    response=httpx.Response(403, request=request),
                    body=None,
                ),
                "authentication failed",
                "project-secret",
                1,
            ),
        ]
        for exc, expected_phrase, forbidden_phrase, expected_calls in cases:
            client = Mock()
            client.interactions.create.side_effect = exc
            with (
                patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
                patch("core.llm_client.genai.Client", return_value=client),
                patch("core.llm_client.time.sleep"),
            ):
                with self.assertRaises(GeminiAPIError) as ctx:
                    generate_text("Explain photosynthesis")

            self.assertIn(expected_phrase, str(ctx.exception).casefold())
            self.assertNotIn(forbidden_phrase, str(ctx.exception))
            self.assertEqual(client.interactions.create.call_count, expected_calls)
            client.close.assert_called_once()

    def test_retry_delay_is_exponential_and_bounded(self) -> None:
        self.assertEqual(
            _retry_delay_seconds(1, RuntimeError()),
            RETRY_INITIAL_DELAY_SECONDS,
        )
        self.assertEqual(
            _retry_delay_seconds(2, RuntimeError()),
            RETRY_INITIAL_DELAY_SECONDS * 2,
        )
        self.assertEqual(
            _retry_delay_seconds(3, RuntimeError()),
            RETRY_MAX_DELAY_SECONDS,
        )
        self.assertEqual(
            _retry_delay_seconds(10, RuntimeError()),
            RETRY_MAX_DELAY_SECONDS,
        )

    def test_retry_delay_honors_retry_after_and_caps_server_values(self) -> None:
        request = httpx.Request("POST", "https://example.invalid/interactions")
        for header, expected_delay in (("1", 1.0), ("30", RETRY_MAX_DELAY_SECONDS)):
            response = httpx.Response(
                429,
                headers={"Retry-After": header},
                request=request,
            )
            error = _interactions_errors.RateLimitError(
                "rate limited",
                response=response,
                body=None,
            )
            self.assertEqual(_retry_delay_seconds(1, error), expected_delay)

        future_date = datetime.now(timezone.utc) + timedelta(seconds=30)
        response = httpx.Response(
            429,
            headers={"Retry-After": format_datetime(future_date, usegmt=True)},
            request=request,
        )
        error = _interactions_errors.RateLimitError(
            "rate limited",
            response=response,
            body=None,
        )
        self.assertEqual(_retry_delay_seconds(1, error), RETRY_MAX_DELAY_SECONDS)

    def test_generate_text_handles_empty_and_blocked_responses(self) -> None:
        empty_client = Mock()
        empty_client.interactions.create.return_value = Mock(
            status="completed", errors=None, output_text="   "
        )
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=empty_client),
        ):
            with self.assertRaisesRegex(GeminiAPIError, "empty response"):
                generate_text("Explain photosynthesis")

        blocked_client = Mock()
        blocked_client.interactions.create.return_value = Mock(
            status="failed",
            errors=[Mock(code="SAFETY", message="Response blocked by safety filter")],
            output_text=None,
        )
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=blocked_client),
        ):
            with self.assertRaisesRegex(GeminiAPIError, "blocked"):
                generate_text("Explain photosynthesis")

    def test_http_retries_transient_statuses_but_not_ambiguous_failures(self) -> None:
        def run_with_handler(handler, sleep_calls=None, **generate_kwargs):
            http_client = httpx.Client(transport=httpx.MockTransport(handler))
            no_sdk_retry_options = types.HttpOptions(
                httpx_client=http_client,
                retry_options=types.HttpRetryOptions(
                    attempts=1,
                    http_status_codes=TRANSIENT_HTTP_STATUS_CODES,
                ),
            )
            with (
                patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
                patch(
                    "core.llm_client._build_http_options",
                    return_value=no_sdk_retry_options,
                ),
                patch("core.llm_client.time.sleep") as sleep,
            ):
                try:
                    return generate_text(
                        "Explain photosynthesis", **generate_kwargs
                    )
                finally:
                    if sleep_calls is not None:
                        sleep_calls.extend(call.args[0] for call in sleep.call_args_list)

        def success_response() -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "id": "i1",
                    "status": "completed",
                    "steps": [
                        {
                            "type": "model_output",
                            "content": [{"type": "text", "text": "Recovered answer"}],
                        }
                    ],
                },
            )

        for status_code in (500, 502, 503, 504, 529):
            calls: list[int] = []

            def transient_then_ok(
                _request: httpx.Request, code: int = status_code
            ) -> httpx.Response:
                self.assertEqual(_request.method, "POST")
                calls.append(1)
                if len(calls) == 1:
                    return httpx.Response(code, json={"error": {"message": "retry"}})
                return success_response()

            sleep_calls: list[float] = []
            with self.subTest(status_code=status_code):
                result = run_with_handler(transient_then_ok, sleep_calls)
                self.assertEqual(result, "Recovered answer")
                self.assertEqual(len(calls), 2)
                self.assertEqual(sleep_calls, [RETRY_INITIAL_DELAY_SECONDS])

        for retry_after, expected_delay in (
            ("1", 1.0),
            ("30", RETRY_MAX_DELAY_SECONDS),
        ):
            calls = []

            def rate_limit_then_ok(
                _request: httpx.Request, delay_header: str = retry_after
            ) -> httpx.Response:
                self.assertEqual(_request.method, "POST")
                calls.append(1)
                if len(calls) == 1:
                    return httpx.Response(
                        429,
                        headers={"Retry-After": delay_header},
                        json={"error": {"message": "rate limit"}},
                    )
                return success_response()

            sleep_calls = []
            with self.subTest(retry_after=retry_after):
                result = run_with_handler(rate_limit_then_ok, sleep_calls)
                self.assertEqual(result, "Recovered answer")
                self.assertEqual(len(calls), 2)
                self.assertEqual(sleep_calls, [expected_delay])

        calls = []

        def persistent_503(_request: httpx.Request) -> httpx.Response:
            self.assertEqual(_request.method, "POST")
            calls.append(1)
            return httpx.Response(503, json={"error": {"message": "unavailable"}})

        with self.assertRaisesRegex(GeminiAPIError, "temporarily unavailable"):
            run_with_handler(persistent_503)
        self.assertEqual(len(calls), 2)

        calls = []

        def persistent_504(_request: httpx.Request) -> httpx.Response:
            self.assertEqual(_request.method, "POST")
            calls.append(1)
            return httpx.Response(504, json={"error": {"message": "gateway timeout"}})

        with self.assertRaisesRegex(GeminiAPIError, "timed out"):
            run_with_handler(persistent_504)
        self.assertEqual(len(calls), 2)

        calls = []

        def connection_dropped(_request: httpx.Request) -> httpx.Response:
            calls.append(1)
            raise httpx.ConnectError("connection dropped", request=_request)

        with self.assertRaisesRegex(GeminiAPIError, "network error"):
            run_with_handler(connection_dropped)
        self.assertEqual(len(calls), 1)

        calls = []

        def request_timed_out(_request: httpx.Request) -> httpx.Response:
            calls.append(1)
            raise httpx.ReadTimeout("read timed out", request=_request)

        with self.assertRaisesRegex(GeminiAPIError, "timed out"):
            run_with_handler(request_timed_out)
        self.assertEqual(len(calls), 1)

        calls = []

        def auth_failed(_request: httpx.Request) -> httpx.Response:
            self.assertEqual(_request.method, "POST")
            calls.append(1)
            return httpx.Response(401, json={"error": {"message": "bad key"}})

        with self.assertRaisesRegex(GeminiAPIError, "authentication failed"):
            run_with_handler(auth_failed)
        self.assertEqual(len(calls), 1)

    def test_total_timeout_skips_retry_when_backoff_would_exceed_deadline(self) -> None:
        request = httpx.Request("POST", "https://example.invalid/interactions")
        rate_limit = _interactions_errors.RateLimitError(
            "rate limited",
            response=httpx.Response(429, request=request),
            body=None,
        )
        client = Mock()
        client.interactions.create.side_effect = rate_limit
        with (
            patch("core.llm_client.get_gemini_api_key", return_value="test-key"),
            patch("core.llm_client.genai.Client", return_value=client),
            patch("core.llm_client.time.monotonic", return_value=100.0),
            patch("core.llm_client.time.sleep") as sleep,
        ):
            with self.assertRaisesRegex(GeminiAPIError, "rate limit"):
                generate_text(
                    "Explain photosynthesis",
                    retry_attempts=2,
                    total_timeout_seconds=0.1,
                )

        client.interactions.create.assert_called_once()
        sleep.assert_not_called()
        client.close.assert_called_once()


class StructuredResponseTests(unittest.TestCase):
    def test_parsers_extract_fenced_json_with_surrounding_text(self) -> None:
        tutor = (
            "Tutor response:\n```json\n"
            '{"explanation":"Step one explains the main idea and shows how its parts '
            'connect to the topic.",'
            '"key_takeaways":["A useful fact.","A second fact.","A third fact."],'
            '"follow_up_questions":["What happens first?","Why does it happen?",'
            '"What changes if the input changes?"]}'
            "\n```\n"
        )
        self.assertEqual(
            parse_tutor_response(tutor)["explanation"],
            "Step one explains the main idea and shows how its parts connect to the topic.",
        )

        quiz = (
            "Here is the quiz:\n```json\n"
            '{"questions":[{"question":"Which option preserves order?",'
            '"concept":"Sequences","options":["Keep order","Sort items",'
            '"Remove items","Reverse items"],"correct_answer":"A",'
            '"explanation":"Keeping order preserves the positions of all items in the sequence."}]}'
            "\n```\nGenerated for practice."
        )
        self.assertEqual(parse_quiz_response(quiz)[0]["correct_answer"], "A")

        notes = (
            "```json\n"
            '{"title":"Sequences","key_takeaways":["A","B","C"],'
            '"sections":[{"heading":"Overview","content":"Sequences keep order."}],'
            '"additional_explanations":[],"source_limitations":""}'
            "\n```"
        )
        self.assertEqual(parse_notes_response(notes)["title"], "Sequences")

        flashcards = (
            "Cards follow:\n```json\n"
            '{"cards":[{"concept":"Sequence","front":"What is order?",'
            '"back":"The arrangement of items."}]}'
            "\n```"
        )
        self.assertEqual(
            parse_flashcard_response(flashcards)[0]["question"],
            "What is order?",
        )

    def test_tutor_response_requires_three_follow_up_questions(self) -> None:
        result = parse_tutor_response(
            '{"explanation":"This explanation walks through the concept in a clear, '
            'connected sequence of ideas for the learner.",'
            '"key_takeaways":["First takeaway.","Second takeaway.","Third takeaway."],'
            '"follow_up_questions":["Question one?","Question two?","Question three?"]}'
        )

        self.assertEqual(len(result["follow_up_questions"]), 3)
        self.assertIn("walks through the concept", result["explanation"])

        with self.assertRaisesRegex(ValueError, "exactly three"):
            parse_tutor_response(
                '{"explanation":"This explanation walks through the concept in a clear, '
                'connected sequence of ideas for the learner.",'
                '"key_takeaways":["First takeaway.","Second takeaway.","Third takeaway."],'
                '"follow_up_questions":["Question one?"]}'
            )
        duplicate_questions = (
            '{"explanation":"This explanation walks through the concept in a clear, '
            'connected sequence of ideas for the learner.",'
            '"key_takeaways":["First takeaway.","Second takeaway.","Third takeaway."],'
            '"follow_up_questions":["What is a sequence?","What is a sequence?",'
            '"How does its order work?"]}'
        )
        with self.assertRaisesRegex(ValueError, "repeated follow-up"):
            parse_tutor_response(duplicate_questions)
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            parse_tutor_response('```json\n{"explanation":')

    def test_tutor_response_rejects_empty_and_incomplete_content(self) -> None:
        with self.assertRaisesRegex(ValueError, "empty or invalid"):
            parse_tutor_response(" ")
        with self.assertRaisesRegex(ValueError, "incomplete explanation"):
            parse_tutor_response(
                '{"explanation":"Too short.",'
                '"key_takeaways":["One","Two","Three"],'
                '"follow_up_questions":["One?","Two?","Three?"]}'
            )

    def test_quiz_response_is_parsed(self) -> None:
        response = (
            '{"questions":[{"question":"Q?","concept":"Sequences",'
            '"options":["A","B","C","D"],'
            '"correct_answer":"B","explanation":"Option B is right because it preserves '
            'the original sequence order in this case."}]}'
        )

        question = parse_quiz_response(response)[0]
        self.assertEqual(question["question"], "Q?")
        self.assertEqual(question["concept"], "Sequences")
        self.assertEqual(question["options"], ["A", "B", "C", "D"])
        self.assertEqual(question["correct_answer"], "B")
        self.assertEqual(
            question["explanation"],
            "Option B is right because it preserves the original sequence order in this case.",
        )
        self.assertEqual(correct_answer_index(question), 1)

    def test_quiz_response_rejects_invalid_answer_keys(self) -> None:
        response = (
            '{"questions":[{"question":"Q?","concept":"Sequences",'
            '"options":["A","B","C","D"],'
            '"correct_answer":"E","explanation":"This explanation has enough words to validate."}]}'
        )

        with self.assertRaisesRegex(ValueError, "invalid format"):
            parse_quiz_response(response)

    def test_quiz_response_must_match_requested_count(self) -> None:
        response = (
            '{"questions":[{"question":"Q?","concept":"Sequences",'
            '"options":["A","B","C","D"],'
            '"correct_answer":"B","explanation":"Option B is right because it preserves '
            'the original sequence order in this case."}]}'
        )

        with self.assertRaisesRegex(ValueError, "2 were requested"):
            parse_quiz_response(response, expected_count=2)

    def test_quiz_response_rejects_duplicate_options_questions_and_weak_explanations(
        self,
    ) -> None:
        question = {
            "question": "Which approach preserves the sequence order?",
            "concept": "Sequence order",
            "options": ["Keep order", "Keep order", "Sort items", "Remove items"],
            "correct_answer": "A",
            "explanation": (
                "Keeping the original order preserves sequence positions for every item."
            ),
        }
        with self.assertRaisesRegex(ValueError, "repeated answer options"):
            parse_quiz_response(json.dumps({"questions": [question]}))

        question["options"] = [
            "Keep order",
            "Reverse order",
            "Sort items",
            "Remove items",
        ]
        question["explanation"] = "Because it does."
        with self.assertRaisesRegex(ValueError, "invalid format"):
            parse_quiz_response(json.dumps({"questions": [question]}))

        question["explanation"] = (
            "Keeping the original order preserves each item's sequence position for every item."
        )
        with self.assertRaisesRegex(ValueError, "repeats or closely matches"):
            parse_quiz_response(json.dumps({"questions": [question, question]}))

        near_duplicate = dict(question)
        near_duplicate["question"] = "Which approach preserves sequence order?"
        with self.assertRaisesRegex(ValueError, "repeats or closely matches"):
            parse_quiz_response(
                json.dumps({"questions": [question, near_duplicate]})
            )

    def test_quiz_response_handles_malformed_and_incomplete_payloads(self) -> None:
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            parse_quiz_response('{"questions":')
        with self.assertRaisesRegex(ValueError, "valid JSON quiz response"):
            parse_quiz_response(None)  # type: ignore[arg-type]
        with self.assertRaisesRegex(ValueError, "any questions"):
            parse_quiz_response('{"questions":[]}')

    def test_quiz_options_shuffle_without_losing_correct_mapping(self) -> None:
        questions = [
            {
                "question": f"Question {index}?",
                "concept": f"Concept {index}",
                "options": [
                    f"Choice {index} A",
                    f"Choice {index} B",
                    f"Choice {index} C",
                    f"Choice {index} D",
                ],
                "correct_answer": "C",
                "explanation": "Choice C is right because it matches the stated condition.",
            }
            for index in range(1, 7)
        ]

        shuffled = randomize_quiz_options(questions, random.Random(12))

        self.assertEqual(len(shuffled), len(questions))
        answer_positions = []
        for original, randomized in zip(questions, shuffled):
            original_correct = original["options"][
                correct_answer_index(original)
            ]
            randomized_correct = randomized["options"][
                correct_answer_index(randomized)
            ]
            self.assertEqual(randomized_correct, original_correct)
            self.assertCountEqual(randomized["options"], original["options"])
            answer_positions.append(correct_answer_index(randomized))
        position_counts = [answer_positions.count(index) for index in range(4)]
        self.assertLessEqual(max(position_counts) - min(position_counts), 1)

    def test_quiz_answer_validation_and_scoring_use_selected_indices(self) -> None:
        questions = [
            {
                "question": "Which value is mutable?",
                "concept": "Python data types",
                "options": ["Tuple", "List", "String", "Integer"],
                "correct_answer": "B",
                "explanation": "A list is mutable because its items can be changed.",
            },
            {
                "question": "Which value cannot be reassigned in place?",
                "concept": "Python data types",
                "options": ["List", "Dictionary", "Tuple", "Set"],
                "correct_answer": "C",
                "explanation": "A tuple is immutable, so its items cannot be reassigned.",
            },
        ]

        self.assertEqual(unanswered_question_numbers(questions, {0: 1}), [2])
        self.assertEqual(score_quiz(questions, {0: 1, 1: 2}), 2)
        self.assertEqual(score_quiz(questions, {0: 0, 1: 2}), 1)

    def test_flashcard_response_is_parsed_and_validated(self) -> None:
        self.assertEqual(
            parse_flashcard_response(
                '{"cards":[{"concept":"Lists","question":" Q? ","answer":" A. "}]}'
            ),
            [{"concept": "Lists", "question": "Q?", "answer": "A."}],
        )
        self.assertEqual(
            parse_flashcard_response(
                '{"cards":[{"concept":"Lists","front":" Lists ","back":" A sequence. "}]}'
            ),
            [{"concept": "Lists", "question": "Lists", "answer": "A sequence."}],
        )
        with self.assertRaisesRegex(ValueError, "invalid format"):
            parse_flashcard_response(
                '{"cards":[{"concept":"Lists","question":"Q?","answer":""}]}'
            )

        with self.assertRaisesRegex(ValueError, "2 were requested"):
            parse_flashcard_response(
                '{"cards":[{"concept":"Lists","question":"Q?","answer":"A."}]}',
                expected_count=2,
            )

    def test_flashcard_response_rejects_malformed_and_repeated_cards(self) -> None:
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            parse_flashcard_response('{"cards":')

        repeated_concept = {
            "cards": [
                {"concept": "HTTP status", "question": "What is 200?", "answer": "Success."},
                {"concept": "http-status", "question": "What is 201?", "answer": "Created."},
            ]
        }
        with self.assertRaisesRegex(ValueError, "repeats an earlier"):
            parse_flashcard_response(json.dumps(repeated_concept))

        repeated_question = {
            "cards": [
                {"concept": "Lists", "question": "What is a list?", "answer": "A sequence."},
                {"concept": "Tuples", "question": "What is a list?", "answer": "A collection."},
            ]
        }
        with self.assertRaisesRegex(ValueError, "repeats an earlier"):
            parse_flashcard_response(json.dumps(repeated_question))

        near_duplicate_fronts = {
            "cards": [
                {
                    "concept": "Ordered lists",
                    "front": "Define the sequence order in a list.",
                    "back": "A.",
                },
                {
                    "concept": "Sequence order",
                    "front": "Define the sequence order in list.",
                    "back": "B.",
                },
            ]
        }
        with self.assertRaisesRegex(ValueError, "repeats an earlier"):
            parse_flashcard_response(json.dumps(near_duplicate_fronts))

    def test_flashcard_shuffle_changes_order_without_changing_cards(self) -> None:
        cards = [
            {"concept": f"Concept {i}", "question": f"Question {i}?", "answer": f"Answer {i}."}
            for i in range(1, 6)
        ]
        shuffled = shuffle_flashcards(cards, random.Random(42))

        self.assertCountEqual(shuffled, cards)
        self.assertNotEqual(shuffled, cards)
        self.assertEqual(cards[0]["question"], "Question 1?")

    def test_notes_response_parses_sections_and_required_fields(self) -> None:
        result = parse_notes_response(
            json.dumps(
                {
                    "title": "Photosynthesis",
                    "key_takeaways": [
                        "Plants use light to make sugars.",
                        "Chlorophyll absorbs light energy.",
                        "The process releases oxygen.",
                    ],
                    "sections": [
                        {
                            "heading": "Topic overview",
                            "content": "Plants use light to make sugars.",
                        },
                    ],
                    "additional_explanations": [],
                    "source_limitations": "",
                }
            )
        )

        self.assertEqual(result["title"], "Photosynthesis")
        self.assertEqual(
            result["sections"],
            [
                {
                    "heading": "Topic overview",
                    "content": "Plants use light to make sugars.",
                }
            ],
        )
        self.assertEqual(result["additional_explanations"], [])
        self.assertEqual(result["source_limitations"], "")

    def test_notes_response_validates_malformed_and_incomplete_content(self) -> None:
        with self.assertRaisesRegex(ValueError, "not valid JSON"):
            parse_notes_response('{"title":')
        with self.assertRaisesRegex(ValueError, "missing its sections"):
            parse_notes_response(json.dumps({
                "title": "Topic",
                "key_takeaways": ["A", "B", "C"],
                "additional_explanations": [],
                "source_limitations": "",
            }))
        with self.assertRaisesRegex(ValueError, "source limitations"):
            parse_notes_response(json.dumps({
                "title": "Topic",
                "key_takeaways": ["A", "B", "C"],
                "sections": [{"heading": "Overview", "content": "Content."}],
                "additional_explanations": [],
            }))
        with self.assertRaisesRegex(ValueError, "missing its key takeaways"):
            parse_notes_response(json.dumps({
                "title": "Topic",
                "key_takeaways": ["A", "B"],
                "sections": [{"heading": "Overview", "content": "Content."}],
                "additional_explanations": [],
                "source_limitations": "",
            }))
        with self.assertRaisesRegex(ValueError, "repeated key takeaways"):
            parse_notes_response(json.dumps({
                "title": "Topic",
                "key_takeaways": ["Lists preserve order.", "Lists preserve order.", "Lists are mutable."],
                "sections": [{"heading": "Overview", "content": "Content."}],
                "additional_explanations": [],
                "source_limitations": "",
            }))
        with self.assertRaisesRegex(ValueError, "any useful sections"):
            parse_notes_response(
                json.dumps({
                    "title": "Topic",
                    "key_takeaways": ["A", "B", "C"],
                    "sections": [],
                    "additional_explanations": [],
                    "source_limitations": "",
                })
            )
        with self.assertRaisesRegex(ValueError, "heading or content"):
            parse_notes_response(
                json.dumps({
                    "title": "Topic",
                    "key_takeaways": ["A", "B", "C"],
                    "sections": [{"heading": "Overview"}],
                    "additional_explanations": [],
                    "source_limitations": "",
                })
            )
        with self.assertRaisesRegex(ValueError, "additional explanations"):
            parse_notes_response(json.dumps({
                "title": "Topic",
                "key_takeaways": ["A", "B", "C"],
                "sections": [{"heading": "Overview", "content": "Content."}],
                "source_limitations": "",
            }))

    def test_notes_markdown_includes_notes_and_separates_extra_explanations(self) -> None:
        notes = parse_notes_response(
            json.dumps(
                {
                    "title": "Python lists",
                    "key_takeaways": [
                        "Lists store values in order.",
                        "Lists can contain mixed value types.",
                        "Lists are mutable.",
                    ],
                    "sections": [
                        {"heading": "Important concepts", "content": "- Lists are ordered."}
                    ],
                    "additional_explanations": ["A list can also be changed after creation."],
                    "source_limitations": "The material did not explain list methods.",
                }
            )
        )
        markdown = notes_to_markdown(notes)

        self.assertIn("# Python lists", markdown)
        self.assertIn("## Important concepts", markdown)
        self.assertIn("## Additional explanations (not in the supplied material)", markdown)
        self.assertIn("## Source limitations", markdown)


class TutorPromptTests(unittest.TestCase):
    def test_prompt_targets_level_and_stepwise_grounded_teaching(self) -> None:
        prompt = build_tutor_prompt("Photosynthesis", "School", "Simple")

        self.assertIn("Education level: School", prompt)
        self.assertIn("Assume a school student", prompt)
        self.assertIn("short, numbered steps", prompt)
        self.assertIn("relevant concrete example", prompt)
        self.assertIn("never invent facts, sources, or certainty", prompt)
        self.assertIn("keep the explanation focused", prompt)

    def test_advanced_tutor_prompt_keeps_reasoning_explicit(self) -> None:
        prompt = build_tutor_prompt("Quantum tunneling", "Advanced", "Detailed")

        self.assertIn("meaningful nuance and limitations", prompt)
        self.assertIn("Explain the concept step by step", prompt)
        self.assertIn("define specialized terminology", prompt)


class QuizPromptTests(unittest.TestCase):
    def test_beginner_medium_prompt_for_python_targets_understanding(self) -> None:
        prompt = build_quiz_prompt(
            "Python Programming",
            5,
            "Medium",
            True,
            education_level="Beginner",
        )

        self.assertIn("Python Programming", prompt)
        self.assertIn("exactly 5 questions", prompt)
        self.assertIn("Beginner academic level at medium difficulty", prompt)
        self.assertIn("simple, natural English", prompt)
        self.assertIn("real-world situations", prompt)
        self.assertIn('"concept":"..."', prompt)
        self.assertIn("common mistakes", prompt)
        self.assertIn("exactly one option correct", prompt)
        self.assertIn("Always give a useful explanation", prompt)

    def test_prompt_prioritizes_supplied_study_material(self) -> None:
        prompt = build_quiz_prompt(
            "Lecture notes: cellular respiration releases energy.",
            3,
            "Easy",
            True,
            education_level="Undergraduate",
        )

        self.assertIn("use it as the primary source", prompt)
        self.assertIn("do not add details it does not support", prompt)
        self.assertIn("Connect related ideas or use them in practical situations", prompt)

    def test_advanced_prompt_adapts_complexity(self) -> None:
        prompt = build_quiz_prompt(
            "Distributed Systems",
            4,
            "Hard",
            True,
            education_level="Advanced",
        )

        self.assertIn("Advanced academic level at hard difficulty", prompt)
        self.assertIn("edge cases, and trade-offs", prompt)
        self.assertIn("multi-step reasoning", prompt)
        self.assertIn("without repeating or paraphrasing the same question", prompt)


class NotesPromptTests(unittest.TestCase):
    def test_prompt_adapts_level_style_and_length(self) -> None:
        prompt = build_notes_prompt(
            "Python Programming",
            "",
            "School",
            "Simple",
            "Short",
        )

        self.assertIn("Academic level: School", prompt)
        self.assertIn("Notes style: Simple", prompt)
        self.assertIn("Output length: Short", prompt)
        self.assertIn("familiar words and examples", prompt)
        self.assertIn("short explanations, plain words", prompt)
        self.assertIn("Keep the notes brief", prompt)
        self.assertIn("No study material was supplied", prompt)
        self.assertIn('"sections":[{"heading":"...","content":"..."}]', prompt)

    def test_prompt_prioritizes_source_and_marks_additional_explanations(self) -> None:
        prompt = build_notes_prompt(
            "Python Programming",
            "Lists store values in order.",
            "Advanced",
            "Exam Revision",
            "Detailed",
        )

        self.assertIn("Academic level: Advanced", prompt)
        self.assertIn("Notes style: Exam Revision", prompt)
        self.assertIn("Output length: Detailed", prompt)
        self.assertIn("primary source", prompt)
        self.assertIn("Preserve its important concepts, terminology, and details", prompt)
        self.assertIn("additional_explanations", prompt)
        self.assertIn("source_limitations", prompt)
        self.assertIn("Lists store values in order.", prompt)
        self.assertIn("additional_explanations", prompt)
        self.assertIn("separate from the notes sections", prompt)


class FlashcardPromptTests(unittest.TestCase):
    def test_prompt_adapts_level_difficulty_style_and_source(self) -> None:
        prompt = build_flashcards_prompt(
            "Python lists",
            "Lists are ordered and mutable.",
            6,
            "Question & Answer",
            "Advanced",
            "Hard",
        )

        self.assertIn("exactly 6 cards", prompt)
        self.assertIn("Academic level: Advanced", prompt)
        self.assertIn("Difficulty: Hard", prompt)
        self.assertIn("Question & Answer", prompt)
        self.assertIn("primary source", prompt)
        self.assertIn("distinct important concepts", prompt)
        self.assertIn('"concept":"short unique concept label"', prompt)
        self.assertIn('"front":"...","back":"..."', prompt)
        self.assertIn("short enough to review quickly", prompt)
        self.assertIn("Lists are ordered and mutable.", prompt)

    def test_prompt_without_material_uses_knowledge_for_topic(self) -> None:
        prompt = build_flashcards_prompt(
            "Photosynthesis",
            "",
            5,
            "Definition",
            "School",
            "Easy",
        )

        self.assertIn("No study material was supplied", prompt)
        self.assertIn("established knowledge", prompt)
        self.assertIn("Academic level: School", prompt)
        self.assertIn("Focus on core ideas and simple examples", prompt)
        self.assertIn("Difficulty: Easy", prompt)
        self.assertIn("Do not phrase the front as a question", prompt)
        self.assertIn("same text for the concept field", prompt)

    def test_prompt_defines_front_and_back_for_each_card_style(self) -> None:
        style_guidance = {
            "Question & Answer": "Write each front as one clear, concise question",
            "Definition": "Put only the term or concept on the front",
            "Concept Explanation": "Put only the concept name on the front, not a question",
        }
        for style, guidance in style_guidance.items():
            with self.subTest(style=style):
                prompt = build_flashcards_prompt(
                    "Photosynthesis",
                    "",
                    5,
                    style,
                    "Undergraduate",
                    "Medium",
                )
                self.assertIn(f"in the {style} style", prompt)
                self.assertIn(guidance, prompt)


if __name__ == "__main__":
    unittest.main()
