# AI Study Assistant

An LLM-powered learning application built with **Python**, **Streamlit**, and the **Google Gemini API**.

## Features

1. **AI Tutor**: Explain academic topics at your chosen level and style with key takeaways and follow-up questions.
2. **Quiz Generator**: Generate multiple-choice questions (MCQs) with randomized answer order, scoring, and explanations.
3. **Notes Generator**: Create structured, downloadable revision notes grounded in your topic or supplied study material.
4. **Flashcard Generator**: Generate question-and-answer, definition, or concept-explanation cards with reveal, shuffle, and deck navigation controls.

## Tech Stack

- **Language**: Python 3.13
- **Frontend**: Streamlit (`streamlit>=1.68.0`)
- **LLM SDK**: Google Gemini API (`google-genai>=3.8.0`)
- **Configuration**: `python-dotenv>=1.0.1`
- **Testing**: Python `unittest` and Streamlit `AppTest`

## Project Structure

```text
ai_study_assistant/
├── .env.example                # Template for environment variables
├── .gitignore                  # Git ignore rules
├── README.md                   # Project documentation
├── requirements.txt            # Python dependencies
├── app.py                      # Main Streamlit entry point
├── config/
│   ├── __init__.py
│   └── settings.py             # Environment & app configuration
├── core/
│   ├── __init__.py
│   └── llm_client.py           # Gemini API client wrapper
├── data/
│   └── .gitkeep                # Placeholder for local data directory
├── features/
│   ├── __init__.py             # Feature page registry
│   ├── flashcard_generator.py  # Flashcard Generator module
│   ├── home.py                 # Welcome dashboard module
│   ├── notes_generator.py      # Notes Generator module
│   ├── quiz_generator.py       # Quiz Generator module
│   ├── structured_output.py    # Structured response parsing helpers
│   ├── tutor.py                # AI Tutor module
│   └── ui_helpers.py           # Shared UI helper functions
├── prompts/
│   └── __init__.py             # Prompt builders
└── tests/
    ├── __init__.py
    ├── test_generation.py      # Unit tests for Gemini client, prompts, and parsers
    └── test_ui_smoke.py        # Streamlit AppTest UI smoke tests
```

## Setup Instructions

### 1. Navigate to the project folder

```powershell
cd ai_study_assistant
```

### 2. Create and activate a virtual environment

Create `.venv` if it does not exist yet:

```powershell
python -m venv .venv
```

Activate `.venv`:

- **PowerShell (Windows):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Command Prompt (Windows):**
  ```cmd
  .venv\Scripts\activate.bat
  ```
- **Git Bash (Windows):**
  ```bash
  source .venv/Scripts/activate
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure your API key

1. Copy `.env.example` to `.env`:
   - **PowerShell:**
     ```powershell
     Copy-Item .env.example .env
     ```
   - **macOS / Linux / Git Bash:**
     ```bash
     cp .env.example .env
     ```
2. Open `.env` and replace `your_gemini_api_key_here` with your real Gemini API key.

> Never hardcode API keys in Python files or commit `.env` or `.streamlit/secrets.toml` to Git.

### 5. Run the application

```powershell
python -m streamlit run app.py
```

## Using the Study Tools

- Add a valid `GEMINI_API_KEY` to `.env` before generating AI content. Without it, the dashboard and forms still open, and generation pages explain how to configure the key.
- The AI Tutor, Quiz Generator, Notes Generator, and Flashcard Generator send your entered topic or study text to Gemini. Structured responses are validated before they are displayed.
- The application does not save generated results to disk; download any generated notes you want to keep.

## Tests

Run the unit and UI smoke tests from the project root (with `.venv` activated):

```powershell
python -m unittest discover -s tests -v
python -m pip check
```

Or on Windows without activating `.venv` first:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```
