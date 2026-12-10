"""Reliable wrapper around the Google Gemini Interactions API."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import time
from typing import Any

from google import genai
from google.genai import _interactions_errors, errors, types

from config.settings import GeminiAPIKeyLookupError, get_gemini_api_key

try:
    import httpx
except ImportError:
    try:
        import httpx2 as httpx  # type: ignore[no-redef]
    except ImportError:
        httpx = None  # type: ignore[assignment]

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TIMEOUT_SECONDS = 90.0
DEFAULT_RETRY_ATTEMPTS = 2
MAX_RETRY_ATTEMPTS = 2
RETRY_INITIAL_DELAY_SECONDS = 0.5
RETRY_MAX_DELAY_SECONDS = 2.0
TRANSIENT_HTTP_STATUS_CODES = [408, 429, 500, 502, 503, 504, 529]

_BLOCKED_MARKERS = (
    "safety",
    "blocked",
    "block_reason",
    "content policy",
    "policy",
    "prohibited",
    "filtered",
    "recitation",
)


class GeminiAPIError(RuntimeError):
    """Raised when a Gemini request cannot be completed safely."""


def _build_http_options() -> types.HttpOptions:
    """Disable SDK retries so only safe, classified retries are applied below."""
    return types.HttpOptions(
        retry_options=types.HttpRetryOptions(
            attempts=1,
            http_status_codes=list(TRANSIENT_HTTP_STATUS_CODES),
        )
    )


def _extract_status_code(exc: Exception) -> int | None:
    """Read an HTTP status code from either Interactions or GenAI SDK exceptions."""
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and value > 0:
            return value
    return None


def _retry_after_seconds(exc: Exception) -> float | None:
    """Return a bounded delay from an HTTP Retry-After header, if present."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    value = headers.get("Retry-After") if headers is not None else None
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        delay = float(int(value))
    except (ValueError, OverflowError):
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        delay = (retry_at - datetime.now(timezone.utc)).total_seconds()

    return min(max(delay, 0.0), RETRY_MAX_DELAY_SECONDS)


def _retry_delay_seconds(retry_number: int, exc: Exception) -> float:
    """Use a capped exponential delay, preferring a valid server Retry-After."""
    retry_after = _retry_after_seconds(exc)
    if retry_after is not None:
        return retry_after

    exponent = max(retry_number - 1, 0)
    return min(
        RETRY_INITIAL_DELAY_SECONDS * (2**exponent),
        RETRY_MAX_DELAY_SECONDS,
    )


def _is_retryable_http_error(exc: Exception) -> bool:
    """Retry only explicit transient HTTP responses, not ambiguous transport failures."""
    return (
        getattr(exc, "response", None) is not None
        and _extract_status_code(exc) in TRANSIENT_HTTP_STATUS_CODES
    )


def _contains_blocked_marker(text: str) -> bool:
    lowered = text.casefold()
    return any(marker in lowered for marker in _BLOCKED_MARKERS)


def _classify_exception(exc: Exception) -> GeminiAPIError:
    """Map SDK and transport exceptions to clear, non-sensitive user messages."""
    timeout_types: tuple[type[BaseException], ...] = (
        TimeoutError,
        _interactions_errors.APITimeoutError,
    )
    if httpx is not None:
        timeout_types = (*timeout_types, httpx.TimeoutException)

    if isinstance(exc, timeout_types):
        return GeminiAPIError("The Gemini request timed out. Please try again.")

    status_code = _extract_status_code(exc)

    if (
        isinstance(
            exc,
            (
                _interactions_errors.AuthenticationError,
                _interactions_errors.PermissionDeniedError,
            ),
        )
        or status_code in (401, 403)
    ):
        return GeminiAPIError(
            "Gemini authentication failed. Check that GEMINI_API_KEY is valid and has API access."
        )

    if isinstance(exc, _interactions_errors.RateLimitError) or status_code == 429:
        return GeminiAPIError(
            "Gemini rate limit reached (HTTP 429). Please wait a moment and try again."
        )

    network_types: tuple[type[BaseException], ...] = (
        ConnectionError,
        _interactions_errors.APIConnectionError,
    )
    if httpx is not None:
        network_types = (*network_types, httpx.NetworkError)

    if isinstance(exc, network_types) or (
        isinstance(exc, OSError) and not isinstance(exc, TimeoutError)
    ):
        return GeminiAPIError(
            "Could not connect to Gemini due to a network error. Check your connection and try again."
        )

    if status_code in (408, 504):
        return GeminiAPIError("The Gemini request timed out. Please try again.")

    if _contains_blocked_marker(str(exc)):
        return GeminiAPIError(
            "Gemini blocked this request due to safety or content policies. "
            "Try rephrasing your topic or study material."
        )

    if (
        isinstance(
            exc,
            (
                _interactions_errors.BadRequestError,
                _interactions_errors.NotFoundError,
                _interactions_errors.UnprocessableEntityError,
            ),
        )
        or status_code in (400, 404, 422)
    ):
        return GeminiAPIError(
            "Gemini could not process this request. Please check your input and try again."
        )

    if (
        isinstance(exc, _interactions_errors.InternalServerError)
        or (status_code is not None and status_code >= 500)
        or isinstance(exc, errors.ServerError)
    ):
        return GeminiAPIError(
            "The Gemini service is temporarily unavailable. Please try again shortly."
        )

    return GeminiAPIError("Gemini could not complete your request. Please try again.")


def _collect_error_text(response: Any) -> str:
    """Collect any error codes or messages attached to an Interaction response."""
    parts: list[str] = []
    response_errors = getattr(response, "errors", None)
    if isinstance(response_errors, (list, tuple)):
        for err in response_errors:
            code = getattr(err, "code", None)
            message = getattr(err, "message", None)
            if isinstance(code, str) and code.strip():
                parts.append(code.strip())
            if isinstance(message, str) and message.strip():
                parts.append(message.strip())

    steps = getattr(response, "steps", None)
    if isinstance(steps, (list, tuple)):
        for step in steps:
            step_error = getattr(step, "error", None)
            if step_error is not None:
                code = getattr(step_error, "code", None)
                message = getattr(step_error, "message", None)
                if isinstance(code, str) and code.strip():
                    parts.append(code.strip())
                if isinstance(message, str) and message.strip():
                    parts.append(message.strip())

    return " ".join(parts)


def _extract_output_text(response: Any) -> str:
    """Validate an Interaction response and extract non-empty generated text."""
    status = getattr(response, "status", None)
    status_str = status.casefold() if isinstance(status, str) else ""
    error_text = _collect_error_text(response)

    if _contains_blocked_marker(f"{status_str} {error_text}"):
        raise GeminiAPIError(
            "Gemini blocked this response due to safety or content policies. "
            "Try rephrasing your topic or study material."
        )

    if status_str in ("incomplete", "budget_exceeded"):
        raise GeminiAPIError(
            "Gemini stopped before finishing the response. "
            "Try narrowing your topic or requesting fewer items."
        )

    if status_str in ("failed", "cancelled") or error_text:
        raise GeminiAPIError("Gemini could not complete this request. Please try again.")

    text = getattr(response, "output_text", None)
    if not isinstance(text, str) or not text.strip():
        raise GeminiAPIError("Gemini returned an empty response. Please try again.")

    return text.strip()


def generate_text(
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.3,
    json_mode: bool = False,
    request_timeout_seconds: float | None = DEFAULT_TIMEOUT_SECONDS,
    retry_attempts: int | None = DEFAULT_RETRY_ATTEMPTS,
    total_timeout_seconds: float | None = None,
) -> str:
    """Generate text with Gemini, raising a clear error if setup or the request fails."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must not be empty.")

    try:
        api_key = get_gemini_api_key()
    except GeminiAPIKeyLookupError as exc:
        raise GeminiAPIError(str(exc)) from None
    if not api_key:
        raise GeminiAPIError(
            "Gemini is not configured. Add your API key as GEMINI_API_KEY in the "
            "project's .env file or Streamlit secrets, then restart the app."
        )

    effective_timeout = (
        DEFAULT_TIMEOUT_SECONDS
        if request_timeout_seconds is None
        else request_timeout_seconds
    )
    if effective_timeout <= 0:
        raise ValueError("Request timeout must be greater than zero.")

    if total_timeout_seconds is not None and total_timeout_seconds <= 0:
        raise ValueError("Total timeout must be greater than zero.")

    effective_attempts = (
        DEFAULT_RETRY_ATTEMPTS if retry_attempts is None else retry_attempts
    )
    if effective_attempts < 1 or effective_attempts > MAX_RETRY_ATTEMPTS:
        raise ValueError(
            f"Retry attempts must be between 1 and {MAX_RETRY_ATTEMPTS}."
        )

    deadline = (
        time.monotonic() + total_timeout_seconds
        if total_timeout_seconds is not None
        else None
    )
    client = genai.Client(
        api_key=api_key,
        http_options=_build_http_options(),
    )
    try:
        for attempt in range(1, effective_attempts + 1):
            attempt_timeout = effective_timeout
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise GeminiAPIError(
                        "The Gemini request timed out. Please try again."
                    )
                attempt_timeout = min(attempt_timeout, remaining)

            try:
                response = client.interactions.create(
                    api_version="v1beta",
                    model=model,
                    input=prompt,
                    generation_config={"temperature": temperature},
                    response_format=(
                        {"type": "text", "mime_type": "application/json"}
                        if json_mode
                        else None
                    ),
                    timeout=attempt_timeout,
                )
                return _extract_output_text(response)
            except GeminiAPIError:
                raise
            except Exception as exc:
                if (
                    attempt < effective_attempts
                    and _is_retryable_http_error(exc)
                ):
                    delay = _retry_delay_seconds(attempt, exc)
                    if deadline is not None and delay >= deadline - time.monotonic():
                        raise _classify_exception(exc) from exc
                    time.sleep(delay)
                    continue
                raise _classify_exception(exc) from exc
    finally:
        client.close()

    raise GeminiAPIError("Gemini could not complete your request. Please try again.")
