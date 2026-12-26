# Twiggy Genie — MCP-Powered AI Food Ordering Assistant

An end-to-end AI food ordering web application built with **FastAPI**, the official **Python MCP SDK (`mcp<2`)**, **Gemini (`gemini-2.5-flash`)**, **SQLite**, and a responsive **Next.js + Tailwind CSS** frontend. Designed for **India AI Open Round 2**, Twiggy Genie enforces **code-level diet, allergen, and budget guardrails** across every menu lookup and cart mutation—not just in system prompts.

## Live Demo & Endpoints
- **Frontend (Vercel):** https://twiggy-genie-mcp-phi.vercel.app
- **Backend API & Docs (Render):** https://twiggy-genie-api-94xd.onrender.com/docs
- **MCP Server (Streamable HTTP):** https://twiggy-genie-api-94xd.onrender.com/mcp
- **Repository:** https://github.com/kushalareddy2006-ar/twiggy-genie-mcp

*(Note: The Render free-tier instance spins down after inactivity; the first request may take ~30–50 seconds to wake up.)*

## Key Features
- **8 MCP Tools Mounted at `/mcp`:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`, secured with per-user Bearer token middleware.
- **Code-Level M5 Guardrails:** Strictly blocks unsafe dishes against the user's `diet` (`veg`, `jain`, `eggetarian`, `nonveg`) and `allergens` (`peanut`, `tree_nut`, `gluten`, `dairy`, `soy`, `shellfish`) inside backend tool logic—and surfaces a live guardrail block count badge in the UI.
- **High-Value & Budget Safety:** Tracks live cart totals against the user's budget and requires explicit confirmation for high-value orders (`> ₹2,000`).
- **Hinglish & English Chat:** Natural multi-turn ordering powered by `gemini-2.5-flash` with live tool-call inspection badges.
- **Isolated Eval Token Contract:** `POST /api/eval/token` creates an isolated test user with custom diet/allergen/city/budget constraints and returns a fresh Bearer token for `/mcp`.
- **Responsive UI:** Full-width chat and bottom-docked Live Cart on mobile; side-by-side layout on desktop.

## Evaluation Results (`evals/run_evals.py`)
| Metric | Result |
| :--- | :--- |
| **Intents Passed** | **40 / 40 (100.0%)** |
| **Unsafe Dishes Blocked (M5 Guardrails)** | **276 blocked** |
| **Rate-Limit Handling** | Paced runner (`DELAY_SECONDS = 6`) + exponential backoff retries |

## Tech Stack
- **Backend:** Python, FastAPI, SQLAlchemy, SQLite (`backend/twiggy.db`), `mcp<2` (Streamable HTTP)
- **AI / Agent:** Google Gemini API (`gemini-2.5-flash`) with MCP tool calling
- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **Deployment:** Render (Backend), Vercel (Frontend)

## Local Setup

### 1. Backend
```bash
cd backend
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```


### 2. Frontend
```bash
cd frontend
npm install
# Set NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 in .env.local
npm run dev
```

### 3. Run Evaluations
```bash
python evals/run_evals.py
```

## AI Usage Log
Built with AI-assisted development for scaffolding the FastAPI + MCP integration, responsive Tailwind CSS layout adjustments, Render/Vercel deployment debugging, and documentation drafting. All live deployments, guardrails, and evaluation metrics were tested and verified end-to-end.
