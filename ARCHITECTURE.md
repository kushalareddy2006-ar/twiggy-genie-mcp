
# Twiggy Genie — System Architecture

## High-Level Architecture

```text
┌──────────────────────────────────────────────────────────┐
│              Next.js Frontend (Vercel)                   │
│  Profile Setup • Chat UI • Tool Inspector • Live Cart    │
│  (Responsive: stacked on mobile, side-by-side desktop)   │
└───────────────────────────┬──────────────────────────────┘
                            │ HTTPS (REST + Bearer JWT)
                            ▼
┌──────────────────────────────────────────────────────────┐
│              FastAPI Backend (Render)                    │
│  • /api/auth/*      (signup, login, me)                  │
│  • /api/eval/token  (isolated eval user + Bearer token)  │
│  • /api/chat        (Gemini agent loop + tool calling)   │
│  • /api/*           (REST commerce endpoints)            │
│  • /mcp             (MCP Streamable HTTP + auth mw)      │
└─────────────┬─────────────────────────────┬──────────────┘
              │                             │
              ▼                             ▼
┌──────────────────────────┐  ┌────────────────────────────┐
│  Gemini API              │  │  SQLite (backend/twiggy.db)│
│  gemini-2.5-flash        │  │  Users, Restaurants,       │
│  (English & Hinglish)    │  │  Dishes, CartItems, Orders │
└──────────────────────────┘  └────────────────────────────┘

```