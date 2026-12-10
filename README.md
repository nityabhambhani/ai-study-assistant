# AI Study Assistant

An AI-powered learning application built with **Python, Streamlit, and Google Gemini API**. Generate explanations, practice quizzes, structured revision notes, and interactive flashcards from a single application.

## 🚀 Live Demo

**[Try AI Study Assistant](https://ai-study-assistant-2026.streamlit.app/)**

**[View Source Code on GitHub](https://github.com/nityabhambhani/ai-study-assistant)**

## ✨ Features

### 1. AI Tutor
- Understand academic topics with AI-generated explanations.
- Choose your learning level and explanation style.
- Get key takeaways and follow-up questions.

### 2. Quiz Generator
- Generate multiple-choice questions (MCQs).
- Randomized answer order.
- Interactive scoring and answer explanations.

### 3. Notes Generator
- Generate structured revision notes.
- Create notes from a topic or supplied study material.
- Download generated notes for future reference.

### 4. Flashcard Generator
- Generate Question & Answer, Definition, and Concept Explanation cards.
- Reveal answers interactively.
- Shuffle cards and navigate through the deck.

## 🛠️ Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.13 | Core programming language |
| Streamlit | Web application interface |
| Google Gemini API | AI-powered content generation |
| Google Gen AI SDK | Gemini API integration |
| python-dotenv | Environment configuration |
| unittest | Automated testing |
| Streamlit AppTest | UI smoke testing |

## 📁 Project Structure

```text
ai_study_assistant/
├── config/
│   └── settings.py
├── core/
│   └── llm_client.py
├── data/
├── features/
│   ├── tutor.py
│   ├── quiz_generator.py
│   ├── notes_generator.py
│   ├── flashcard_generator.py
│   ├── structured_output.py
│   ├── ui_helpers.py
│   └── home.py
├── prompts/
│   └── __init__.py
├── tests/
│   ├── test_generation.py
│   └── test_ui_smoke.py
├── app.py
├── requirements.txt
├── .env.example
└── README.md
```

## ⚙️ Local Setup

### 1. Clone the repository

```bash
git clone https://github.com/nityabhambhani/ai-study-assistant.git
cd ai-study-assistant
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell**
```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure the Gemini API key

Create a `.env` file using `.env.example` as a template.

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Replace the placeholder with your own API key.

### 5. Run the application

```bash
python -m streamlit run app.py
```

Open the local URL displayed in your terminal.

## 🧪 Running Tests

Run the automated test suite:

```bash
python -m unittest discover -s tests -v
```

Check installed dependencies:

```bash
python -m pip check
```

## 🔐 Security

- API keys are stored in environment variables or Streamlit Secrets.
- Sensitive configuration files are excluded through `.gitignore`.
- Never commit `.env` files or expose API keys publicly.

## 👩‍💻 Author

**Nitya Bhambhani**

[GitHub](https://github.com/nityabhambhani)

---

*Built to make learning more interactive, structured, and accessible with Generative AI.*
## 📸 Application Screenshots

### Home Dashboard
![Home Dashboard](screenshots/home.png)

### AI Tutor
![AI Tutor](screenshots/ai-tutor.png)

### Quiz Generator
![Quiz Generator](screenshots/quiz-generator.png)

### Notes Generator
![Notes Generator](screenshots/notes-generator.png)

### Flashcard Generator
![Flashcard Generator](screenshots/flashcard-generator.png)
