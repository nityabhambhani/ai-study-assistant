"""Notes Generator feature module."""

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
from prompts import build_notes_prompt


class NotesSection(TypedDict):
    heading: str
    content: str


class NotesResult(TypedDict):
    title: str
    key_takeaways: list[str]
    sections: list[NotesSection]
    additional_explanations: list[str]
    source_limitations: str


def parse_notes_response(response: str) -> NotesResult:
    """Parse and validate the structured notes returned by Gemini."""
    payload = extract_json_payload(response, "notes")

    if not isinstance(payload, dict):
        raise ValueError("The notes response must be a JSON object.")

    title = payload.get("title")
    raw_takeaways = payload.get("key_takeaways")
    raw_sections = payload.get("sections")
    raw_additional = payload.get("additional_explanations")
    source_limitations = payload.get("source_limitations")

    if not isinstance(title, str) or not title.strip():
        raise ValueError("The notes response is missing a title.")
    if (
        not isinstance(raw_takeaways, list)
        or not 3 <= len(raw_takeaways) <= 5
        or not all(isinstance(item, str) and item.strip() for item in raw_takeaways)
    ):
        raise ValueError("The notes response is missing its key takeaways.")
    if not isinstance(raw_sections, list):
        raise ValueError("The notes response is missing its sections.")
    if not isinstance(raw_additional, list) or not all(
        isinstance(item, str) and item.strip() for item in raw_additional
    ):
        raise ValueError("The additional explanations have an invalid format.")
    if not isinstance(source_limitations, str):
        raise ValueError("The source limitations have an invalid format.")

    sections: list[NotesSection] = []
    for raw_section in raw_sections:
        if not isinstance(raw_section, dict):
            raise ValueError("A notes section has an invalid format.")
        heading = raw_section.get("heading")
        content = raw_section.get("content")
        if (
            not isinstance(heading, str)
            or not heading.strip()
            or not isinstance(content, str)
            or not content.strip()
        ):
            raise ValueError("A notes section is missing its heading or content.")
        sections.append({"heading": heading.strip(), "content": content.strip()})

    if not sections:
        raise ValueError("The notes response does not contain any useful sections.")

    key_takeaways = [item.strip() for item in raw_takeaways]
    if any(
        has_near_duplicate(takeaway, key_takeaways[:index])
        for index, takeaway in enumerate(key_takeaways)
    ):
        raise ValueError("The notes contain repeated key takeaways.")

    return {
        "title": title.strip(),
        "key_takeaways": key_takeaways,
        "sections": sections,
        "additional_explanations": [item.strip() for item in raw_additional],
        "source_limitations": source_limitations.strip(),
    }


def notes_to_markdown(notes: NotesResult) -> str:
    """Format validated notes for copying or downloading."""
    lines = [f"# {notes['title']}", "", "## Key takeaways", ""]
    lines.extend(f"- {item}" for item in notes.get("key_takeaways", []))
    for section in notes["sections"]:
        lines.extend(["", f"## {section['heading']}", "", section["content"]])

    if notes["additional_explanations"]:
        lines.extend(
            ["", "## Additional explanations (not in the supplied material)", ""]
        )
        lines.extend(f"- {item}" for item in notes["additional_explanations"])

    if notes["source_limitations"]:
        lines.extend(["", "## Source limitations", "", notes["source_limitations"]])

    return "\n".join(lines)


def _generate_notes(
    topic: str,
    study_material: str,
    academic_level: str,
    note_style: str,
    length: str,
) -> None:
    prompt = build_notes_prompt(
        topic, study_material, academic_level, note_style, length
    )
    with generation_loading("Creating your study notes..."):
        response = generate_text(
            prompt,
            json_mode=True,
            request_timeout_seconds=180,
            retry_attempts=2,
            total_timeout_seconds=185,
        )
        st.session_state["notes_result"] = parse_notes_response(response)


def _generate_current_notes() -> None:
    """Generate notes using the current form values, reporting user-facing errors."""
    topic = st.session_state.get("notes_topic_input", "").strip()
    if not topic:
        st.warning("Please enter a topic to create notes.")
        return

    try:
        _generate_notes(
            topic,
            st.session_state.get("notes_material_input", "").strip(),
            st.session_state.get("notes_level_input", "School"),
            st.session_state.get("notes_style_input", "Simple"),
            st.session_state.get("notes_length_input", "Short"),
        )
    except GeminiAPIError as error:
        error_text = str(error).casefold()
        if any(
            marker in error_text
            for marker in ("timeout", "timed out", "deadline exceeded")
        ):
            render_generation_error(
                "Notes generation timed out. No new notes were created; please try again."
            )
        else:
            render_generation_error(error)
    except ValueError as error:
        render_generation_error(error)


def _render_notes(notes: NotesResult) -> None:
    markdown_notes = notes_to_markdown(notes)
    with st.container(border=True, key="notes-result-card"):
        st.markdown(f"### {notes['title']}")
        st.markdown("#### Key takeaways")
        for takeaway in notes.get("key_takeaways", []):
            st.markdown(f"- {takeaway}")

        for index, section in enumerate(notes["sections"]):
            with st.expander(section["heading"], expanded=index == 0):
                with st.container(border=True, key=f"notes-section-card-{index}"):
                    heading = section["heading"].casefold()
                    if "definition" in heading:
                        st.caption("KEY DEFINITIONS")
                    elif "concept" in heading:
                        st.caption("IMPORTANT CONCEPTS")

                    st.markdown(section["content"])

        if notes["additional_explanations"]:
            with st.expander("Additional explanations (not in your material)"):
                for explanation in notes["additional_explanations"]:
                    st.markdown(f"- {explanation}")

        if notes["source_limitations"]:
            st.markdown("#### Source limitations")
            st.caption(notes["source_limitations"])

        with st.expander("Copy Notes"):
            st.caption("Use the copy button on the Markdown block.")
            st.code(markdown_notes, language="markdown", wrap_lines=True)

    markdown_col, text_col = st.columns(2)
    with markdown_col:
        st.download_button(
            "Download Markdown",
            data=markdown_notes,
            file_name="study_notes.md",
            mime="text/markdown",
            key="notes_download_markdown",
            width="stretch",
        )
    with text_col:
        st.download_button(
            "Download Text",
            data=markdown_notes,
            file_name="study_notes.txt",
            mime="text/plain",
            key="notes_download_text",
            width="stretch",
        )


def render() -> None:
    """Render the Notes Generator user interface."""
    render_page_header(
        "📒",
        "Notes Generator",
        "Build clear, focused study notes from a topic or your own study material.",
    )

    with render_intro_card(
        "Create your study notes",
        "Choose a level and style. Your supplied material stays the primary source.",
    ):
        with st.form("notes_form"):
            st.text_input(
                "Topic",
                placeholder="e.g., Photosynthesis or Python Programming",
                key="notes_topic_input",
            )
            st.text_area(
                "Study material (optional)",
                placeholder="Paste lecture notes, a textbook excerpt, or your own study material...",
                height=130,
                key="notes_material_input",
            )
            level_col, style_col, length_col = st.columns(3)
            with level_col:
                st.selectbox(
                    "Academic Level",
                    ["School", "Undergraduate", "Advanced"],
                    key="notes_level_input",
                )
            with style_col:
                st.selectbox(
                    "Notes style",
                    ["Simple", "Detailed", "Exam Revision"],
                    key="notes_style_input",
                )
            with length_col:
                st.selectbox(
                    "Output length",
                    ["Short", "Medium", "Detailed"],
                    key="notes_length_input",
                )
            submitted = st.form_submit_button(
                "Generate Notes",
                type="primary",
                width="stretch",
                key="notes_generate",
            )

    if submitted:
        _generate_current_notes()
    notes = st.session_state.get("notes_result")
    if isinstance(notes, dict):
        regenerate_col, new_session_col = st.columns(2)
        with regenerate_col:
            regenerate = st.button(
                "Regenerate Notes", key="notes_regenerate", width="stretch"
            )
        with new_session_col:
            st.button(
                "Start a New Notes Session",
                key="notes_new_session",
                on_click=_reset_notes_session,
                width="stretch",
            )
        if regenerate:
            _generate_current_notes()
            notes = st.session_state.get("notes_result")
        if isinstance(notes, dict):
            st.subheader("Your notes")
            _render_notes(notes)
    else:
        render_empty_state(
            "Your study notes will appear here",
            "Add a topic above to create a clear, structured set of notes.",
        )


def _reset_notes_session() -> None:
    """Clear generated notes and inputs before starting a fresh session."""
    for key in (
        "notes_result",
        "notes_topic_input",
        "notes_material_input",
        "notes_level_input",
        "notes_style_input",
        "notes_length_input",
    ):
        st.session_state.pop(key, None)
