# Project Phoenix

A series of applied AI projects, each a complete, working application with a Python (FastAPI) backend and, where useful, a Next.js frontend. Every project can run in a safe demo or offline mode, keeps secrets out of the repository, and has automated tests that never call paid APIs.

| # | Project | What it does | Key technology |
|---|---|---|---|
| 01 | [AI Customer Agent](01-AI-Customer-Agent) | Website chatbot that answers business FAQs and books appointments by text or voice | FastAPI, Groq/OpenAI, Next.js 16, Web Speech API |
| 02 | [AI Voice Receptionist](02-AI-Voice-Receptionist) | Phone receptionist: streams caller audio, transcribes it, replies with synthesized speech, captures appointments | FastAPI WebSockets, Twilio Media Streams, Groq STT/LLM/TTS |
| 03 | [Multi-Agent Research Assistant](03-AI-Multi-Agent-Research-Assistant) | Five agents plan, search, analyze, fact-check and write a cited research report | LangGraph, Groq, Tavily, SQLite, Next.js 16 |
| 04 | [AI Workflow Automation](04-AI-Workflow-Automation) | Qualifies sales leads with AI and triggers follow-up automation | FastAPI, SQLAlchemy, Groq, n8n, Next.js 16 |
| 05 | [RAG Knowledge Assistant](05-RAG-Knowledge-Assistant) | Answers learner questions from 811 lessons with cited sources, using hybrid search and a self-correcting agent | LangGraph, fastembed, pgvector / Supabase, BM25, Groq, Next.js 16 |
| 06 | Invoice Automation | *Planned* | |
| 07 | Document AI | *Planned* | |

## Shared conventions

- **Layout:** `NN-Project-Name/backend` (FastAPI) and `NN-Project-Name/frontend` (Next.js). Each project has its own README with setup steps.
- **Configuration:** each `backend/.env.example` and `frontend/.env.example` lists every setting. Copy it to `.env` / `.env.local`. Real `.env` files are git-ignored.
- **LLM provider:** Groq (`llama-3.3-70b-versatile` by default). The model is always set through an environment variable.
- **Graceful degradation:** a missing key or a provider outage falls back to demo behaviour or a clearly recorded failure. Submitted data is never lost.
- **Tests:** `cd NN-Project/backend && pytest`. Tests use temporary storage and fakes, so they run offline with no API keys.

## Quick start (any project)

```powershell
cd 0N-Project-Name\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
pytest
uvicorn main:app --reload --port 8000        # projects 01 and 02
uvicorn app.main:app --reload --port 8000    # projects 03, 04 and 05
```

```powershell
cd 0N-Project-Name\frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

> **Tip for Windows:** OneDrive sync can corrupt `node_modules` and virtual environments. If installs fail with `UNKNOWN` or permission errors, clone the repository to a folder outside OneDrive (for example `C:\Projects`).

## Security

- Never commit `.env`, `.env.local`, databases or `leads.json`. They are git-ignored because they hold keys or personal data.
- Rotate any key immediately if it is ever exposed.
- These are portfolio projects. Production use would need authentication, rate limiting, a managed database and data-retention rules (see each project's *Limitations* section).
