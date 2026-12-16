# MedRAG

MedRAG is a small full stack medical research assistant. It indexes text from uploaded PDFs, finds relevant passages for a question, and uses Gemini to draft a cited answer. It is intended for research and learning, not diagnosis or treatment.

## Stack

- **Frontend:** React, TypeScript, Vite
- **API:** Python, FastAPI
- **Application database:** PostgreSQL (documents and chat history)
- **Semantic search:** ChromaDB with sentence-transformer embeddings
- **Answer generation:** Google Gemini API

## Run locally

Prerequisites: Python 3.10+, Node.js 18+, a running PostgreSQL server, and a Gemini API key.

1. Create a PostgreSQL database and configure the backend. In the `MEDREG` folder, copy `.env.example` to `.env` and set `DATABASE_URL` to that database, plus `GEMINI_API_KEY`.

2. Put the PDFs to search in the `data/` folder. The backend indexes new PDFs there at startup and registers them in PostgreSQL. Already indexed files are skipped on later starts.

3. Install and start the Python API (from `MEDREG`):

   ```bash
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn backend.main:app --reload
   ```

   API docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

4. Install and start the React app in another terminal:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   Open [http://localhost:5173](http://localhost:5173).

The first use downloads the sentence-transformer model, so indexing may take longer. PDFs need extractable text; scanned image PDFs need OCR. PostgreSQL data and the Chroma index are kept in PostgreSQL and `chroma_db/` respectively.

## Configuration

Backend values live in `.env`; see `.env.example`. `DATABASE_URL`, `GEMINI_MODEL`, `UPLOAD_DIR`, `CHROMA_DIR`, and `CORS_ORIGINS` can be changed there. For a deployed frontend, set `VITE_API_URL` at build time to the API base URL ending in `/api` and set `CORS_ORIGINS` to the frontend origin.

## API overview

- `GET /api/health` — health check
- `GET /api/documents`, `POST /api/documents` — list or upload/index a PDF
- `GET /api/sessions`, `POST /api/sessions` — list or create conversations
- `GET /api/sessions/{id}/messages`, `POST /api/sessions/{id}/messages` — read history or ask a question

Interactive API documentation is available at `/docs` while the backend is running.
