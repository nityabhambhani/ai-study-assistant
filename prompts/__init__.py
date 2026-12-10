"""Prompt builders used by the study tools."""


def build_tutor_prompt(
    topic: str,
    education_level: str,
    explanation_style: str,
) -> str:
    style_guidance = {
        "Simple": (
            "Use familiar words, short sentences, and one small example that makes the "
            "main idea easier to understand."
        ),
        "Detailed": (
            "Explain the concept step by step, define important terms, connect related "
            "ideas, and include a worked example where it helps."
        ),
        "Example-based": (
            "Teach the idea through a relevant, concrete example, explaining each step "
            "and linking it back to the concept."
        ),
    }
    guidance = style_guidance.get(explanation_style, style_guidance["Simple"])
    level_guidance = {
        "School": (
            "Assume a school student. Start from familiar prerequisites, use clear "
            "examples, and define technical terms simply."
        ),
        "Undergraduate": (
            "Assume an undergraduate student. Explain core mechanisms and connections, "
            "defining specialized terminology when introduced."
        ),
        "Advanced": (
            "Assume an advanced student. Include meaningful nuance and limitations, "
            "but keep the reasoning explicit and define specialized terminology."
        ),
    }.get(education_level, "Use language appropriate for the selected academic level.")
    return (
        "You are a careful academic tutor. Answer the student's specific topic directly "
        "and keep the explanation focused. Teach the idea in short, numbered steps, "
        "moving from prerequisites to the main reasoning. Define difficult terms when "
        "first used and include a relevant concrete example when it helps. Do not pad "
        "the answer with generic introductions or unrelated facts. Use established "
        "knowledge; never invent facts, sources, or certainty. If a detail is uncertain "
        "or depends on missing context, say so plainly. Return only valid JSON with this "
        "exact shape: "
        '{"explanation":"...","key_takeaways":["..."],'
        '"follow_up_questions":["...","...","..."]}. '
        "The explanation must teach the requested topic in enough detail to follow, "
        "key_takeaways must contain 3 to 5 concise, non-repeating facts from it, and "
        "follow_up_questions must contain exactly three distinct, clear questions that "
        "check understanding.\n"
        f"Education level: {education_level}\n"
        f"Level guidance: {level_guidance}\n"
        f"Explanation style: {explanation_style}\n"
        f"Style guidance: {guidance}\n"
        f"Academic topic:\n{topic}"
    )


def build_quiz_prompt(
    source: str,
    question_count: int,
    difficulty: str,
    show_explanations: bool,
    education_level: str = "Beginner",
) -> str:
    level_guidance = {
        "Beginner": (
            "Use familiar situations and check basic understanding or one simple step. "
            "Explain any technical term in plain language."
        ),
        "School": (
            "Use familiar situations and check basic understanding or one simple step. "
            "Explain any technical term in plain language."
        ),
        "Intermediate": (
            "Connect related ideas or use them in everyday practical situations. "
            "Keep the wording direct and avoid obscure details."
        ),
        "Undergraduate": (
            "Connect related ideas or use them in practical situations. Keep wording "
            "direct and explain technical terms when needed."
        ),
        "Advanced": (
            "Test deeper reasoning, edge cases, and trade-offs with realistic examples. "
            "Keep sentences clear even when the idea is challenging."
        ),
    }
    difficulty_guidance = {
        "easy": "Use direct questions and simple one-step examples.",
        "medium": "Use practical examples that need understanding, not difficult wording.",
        "hard": "Use multi-step reasoning, but never make the question vague or tricky.",
    }
    return (
        "Create an accurate multiple-choice study quiz using the supplied topic or "
        "study material. If it is only a topic, use well-established knowledge. "
        "When supplied text includes study material, use it as the primary source and "
        "do not add details it does not support or contradict it. Do not invent facts. "
        "Return only valid JSON "
        "with this shape: "
        '{"questions":[{"question":"...","concept":"...","options":'
        '["...","...","...","..."],"correct_answer":"A","explanation":"..."}]}. '
        f"Create exactly {question_count} questions for the {education_level} academic "
        f"level at {difficulty.lower()} difficulty. "
        f"Level guidance: {level_guidance.get(education_level, level_guidance['Beginner'])} "
        f"Difficulty guidance: {difficulty_guidance.get(difficulty.lower(), difficulty_guidance['medium'])} "
        "Write in simple, natural English. Keep questions short and use common words "
        "and clear sentence structure. Avoid academic-sounding wording when a simple "
        "phrase works. Explain a technical term briefly when it is needed. "
        "Test understanding with a mix of concepts, practical tasks, and real-world "
        "situations; do not make every question a definition. Test different concepts "
        "without repeating or paraphrasing the same question or idea. "
        "Give each question a short plain-language concept label for the results page. "
        "Use exactly four short, distinct, believable answer options based on common "
        "mistakes. Keep their wording and length similar so the right answer is not "
        "obvious. Avoid silly choices, clues, and unrelated distractors. "
        "Make exactly one option correct; all other options must be plausible but clearly "
        "incorrect under the stated assumptions. State needed assumptions in the question. "
        "Avoid ambiguity, trick wording, and misleading simplifications. "
        "Keep all facts technically accurate. Set correct_answer to the letter A, B, "
        "C, or D of the one correct option. "
        + (
            "Show explanations in the results after submission. "
            if show_explanations
            else "Keep explanations available for review after submission. "
        )
        + "Always give a useful explanation of the underlying idea and why the correct "
        "option is right. When useful, clarify the misconception behind the closest "
        "distractor. Use simple, direct language."
        + f"\nStudy material:\n{source}"
    )


def build_notes_prompt(
    topic: str,
    study_material: str,
    academic_level: str,
    note_style: str,
    length: str,
) -> str:
    """Build grounded, level-aware instructions for structured study notes."""
    level_guidance = {
        "School": (
            "Assume a school student. Explain ideas with familiar words and examples. "
            "Define any necessary technical term simply."
        ),
        "Undergraduate": (
            "Assume an undergraduate student. Explain core ideas and useful connections "
            "without adding needless jargon."
        ),
        "Advanced": (
            "Assume an advanced student. Include meaningful detail, nuance, and relevant "
            "connections, while keeping sentences clear and defining specialized terms."
        ),
    }.get(academic_level, "Use clear language appropriate to the selected academic level.")
    style_guidance = {
        "Simple": "Use short explanations, plain words, and a few helpful examples.",
        "Detailed": (
            "Explain important ideas step by step and include examples or applications "
            "where they help understanding."
        ),
        "Exam Revision": (
            "Prioritize high-value exam points, clear definitions, key comparisons, and "
            "quick recall. Keep each point concise."
        ),
    }.get(note_style, "Use a clear, student-friendly notes style.")
    length_guidance = {
        "Short": "Keep the notes brief, but retain every important idea from the material.",
        "Medium": "Give enough detail to explain the main ideas without repetition.",
        "Detailed": (
            "Give thorough explanations while staying focused and avoiding repeated content."
        ),
    }.get(length, "Use a moderate amount of detail.")

    source_guidance = (
        "The student's supplied study material is the primary source. Preserve its important "
        "concepts, terminology, and details. Do not silently add facts that the material does "
        "not support. If an extra explanation would help, put it only in "
        "'additional_explanations', separate from the notes sections. If the material does "
        "not contain enough information, explain that in 'source_limitations'. Do not invent "
        "facts, figures, formulas, or references."
        if study_material.strip()
        else (
            "No study material was supplied. Create accurate notes from established knowledge "
            "about the topic. Do not invent facts, figures, formulas, or references."
        )
    )
    return (
        "Create meaningful, accurate study notes rather than a generic summary. Use simple, "
        "natural English, short sentences, and clear headings. Explain necessary technical "
        "terms in plain language. "
        "Bold important terms and definitions with Markdown so students can find them quickly. "
        "Avoid repetition, irrelevant sections, and unsupported claims. Do not omit important "
        "information from supplied material just to meet the requested length. Organize "
        "notes around the topic's actual ideas; include definitions, step-by-step "
        "explanations, examples, comparisons, or revision points when relevant, not as "
        "boilerplate. Include useful sections such as Topic overview, Important concepts, "
        "Key definitions, Examples or applications, Points to remember, and Practice "
        "questions only when they add value. Never include an empty section. Practice "
        "questions should be clear and suitable for the selected level. Also provide 3 to "
        "5 short, distinct key takeaways in the separate key_takeaways field.\n"
        f"Academic level: {academic_level}. {level_guidance}\n"
        f"Notes style: {note_style}. {style_guidance}\n"
        f"Output length: {length}. {length_guidance}\n"
        f"{source_guidance}\n"
        "Return valid JSON only, with this shape: "
        '{"title":"...","key_takeaways":["..."],'
        '"sections":[{"heading":"...","content":"..."}],'
        '"additional_explanations":["..."],"source_limitations":"..."}. '
        "Use Markdown inside each section's content when lists or steps improve readability. "
        "Omit sections that are not relevant. Use an empty array for no additional "
        "explanations and an empty string when there is no source limitation.\n"
        f"Topic: {topic.strip()}\n"
        + (
            f"Student-provided study material:\n{study_material.strip()}"
            if study_material.strip()
            else ""
        )
    )


def build_flashcards_prompt(
    topic: str,
    study_material: str,
    card_count: int,
    card_style: str,
    academic_level: str,
    difficulty: str,
) -> str:
    level_guidance = {
        "Beginner": (
            "Focus on core ideas and simple examples. Define necessary technical words."
        ),
        "School": (
            "Focus on core ideas and simple examples. Define necessary technical words."
        ),
        "Intermediate": (
            "Connect important ideas and use practical examples where they help."
        ),
        "Undergraduate": (
            "Connect important ideas and use practical examples where they help."
        ),
        "Advanced": (
            "Test precise understanding, useful applications, and important nuance "
            "without using needlessly complex wording."
        ),
    }.get(academic_level, "Use language appropriate for the selected academic level.")
    difficulty_guidance = {
        "Easy": "Focus on key ideas and basic recall.",
        "Medium": "Mix recall with understanding and straightforward application.",
        "Hard": "Require deeper reasoning or application while keeping each card clear.",
    }.get(difficulty, "Match the selected difficulty.")
    style_guidance = {
        "Question & Answer": (
            "Write each front as one clear, concise question. Put its direct, accurate "
            "answer on the back."
        ),
        "Definition": (
            "Put only the term or concept on the front, and use that same text for the "
            "concept field. Do not phrase the front as a question, add a question mark, "
            "or include a prompt such as 'What is'. Put a concise, accurate definition "
            "on the back."
        ),
        "Concept Explanation": (
            "Put only the concept name on the front, not a question, and use that same "
            "text for the concept field. Put a concise, clear explanation of that "
            "concept on the back."
        ),
    }.get(
        card_style,
        "Follow the selected style, with concise front text and an accurate back.",
    )
    source_guidance = (
        "Treat the student's study material as the primary source. Keep its important "
        "terminology and facts accurate. Do not add unsupported facts or contradict it. "
        "Create cards only from useful, distinct concepts in that material."
        if study_material.strip()
        else (
            "No study material was supplied. Use accurate, established knowledge about the "
            "topic and avoid unsupported facts."
        )
    )
    return (
        "Create useful active-recall flashcards with concise, self-contained front and "
        "back content matching the selected card style. Each back should be accurate, "
        "focused, and short enough to review quickly; include only context needed to "
        "make it understandable on its own. Avoid vague fronts, repeated or near-duplicate "
        "cards, and unnecessary detail. Cover distinct important concepts and use clear, "
        "student-friendly language. Return valid JSON only with this shape: "
        '{"cards":[{"concept":"short unique concept label","front":"...","back":"..."}]}. '
        f"Create exactly {card_count} cards in the {card_style} style. {style_guidance}\n"
        f"Academic level: {academic_level}. {level_guidance}\n"
        f"Difficulty: {difficulty}. {difficulty_guidance}\n"
        f"{source_guidance}\n"
        f"Topic: {topic.strip()}\n"
        + (
            f"Student-provided study material:\n{study_material.strip()}"
            if study_material.strip()
            else ""
        )
    )
