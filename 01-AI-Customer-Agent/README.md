# Phoenix Project 1: AI Customer Agent

A full-stack customer support chatbot for a sample clinic (Phoenix Hospital). It answers questions about hours, location, services and contact details, and books appointments step by step. Visitors can type or speak (browser speech recognition), and replies can be read aloud.

## Features

- **LLM answers grounded in business data.** Uses Groq (preferred) or OpenAI with a system prompt built from `business_config.py`. The model is told not to invent details.
- **Offline demo mode.** With no API key, rule-based replies still answer the common questions.
- **Appointment booking.** Collects name, phone and preferred time, validates each answer, and supports `cancel` at any point.
- **One session per visitor.** Each browser chat gets its own `session_id`, so two visitors booking at the same time never mix up details. Sessions expire after 30 minutes.
- **Lead storage.** Writes to `leads.json` safely (thread lock, atomic replace). Leads appear on the `/leads` dashboard.
- **Voice.** Speech input and spoken replies in English, Hindi and Telugu, using the Web Speech API (Chrome or Edge).

## Architecture

```text
Next.js chat UI ──POST /chat {message, session_id}──► FastAPI
                                                       │
                     booking.py  ◄── booking intent? ──┤
                     (name → phone → time → LeadStore) │
                                                       ▼
                                   assistant.py: Groq / OpenAI, or demo replies
```

| File | Purpose |
|---|---|
| `backend/main.py` | API routes and app wiring |
| `backend/assistant.py` | Message routing, LLM provider selection, per-session state |
| `backend/booking.py` | Booking intent detection, validation and the booking flow |
| `backend/lead_store.py` | Thread-safe, atomic JSON lead storage |
| `backend/business_config.py` | Single place to change the business details |

## Setup

### Backend

```powershell
cd 01-AI-Customer-Agent\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # add GROQ_API_KEY, or leave it empty for demo mode
uvicorn main:app --reload --port 8000
```

### Frontend

```powershell
cd 01-AI-Customer-Agent\frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open http://localhost:3000. The leads dashboard is at http://localhost:3000/leads.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Status and active mode (`groq`, `openai` or `demo`) |
| GET | `/business-config` | Public business details and welcome message |
| POST | `/chat` | `{message, session_id?}` → `{reply, session_id}` |
| GET | `/leads` | Saved appointment requests |

## Tests

```powershell
cd backend
pytest
```

The tests run in demo mode with a temporary leads file. They never call an LLM or touch your real `leads.json`.

## Limitations

- `/leads` has no authentication. Do not expose it publicly while it holds real customer data.
- Sessions live in memory, so they reset when the server restarts and are not shared between multiple workers.
- JSON storage is only for demos. Production would need a database with access control.
