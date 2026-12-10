"""Helpers for extracting structured payloads from model responses."""

import json
from difflib import SequenceMatcher

_NEGATION_WORDS = {"no", "not", "never", "without", "except", "false", "incorrect"}


def extract_json_payload(response: str, response_name: str) -> object:
    """Extract one complete JSON object or array from a model response."""
    if not isinstance(response, str) or not response.strip():
        raise ValueError(f"The {response_name} response was empty or invalid.")

    text = response.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    depth = 0
    in_string = False
    escaped = False
    for index, character in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue

        if character == '"':
            in_string = True
        elif character in "{[":
            if depth == 0:
                try:
                    payload, _ = decoder.raw_decode(text, index)
                except json.JSONDecodeError:
                    depth += 1
                else:
                    return payload
            else:
                depth += 1
        elif character in "}]" and depth:
            depth -= 1

    raise ValueError(f"The {response_name} response was not valid JSON.")


def has_near_duplicate(value: str, previous_values: list[str]) -> bool:
    """Return whether text is effectively repeated after case and spacing normalization."""
    normalized = " ".join(value.casefold().split())
    negations = set(normalized.split()) & _NEGATION_WORDS
    for previous in previous_values:
        normalized_previous = " ".join(previous.casefold().split())
        if negations != (set(normalized_previous.split()) & _NEGATION_WORDS):
            continue
        if SequenceMatcher(None, normalized, normalized_previous).ratio() >= 0.95:
            return True
    return False
