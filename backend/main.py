import hashlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.orm import Session

load_dotenv()

from .database import Base, SessionLocal, engine
from .models import ChatMessage, ChatSession, Document, ProcessedFile
from .rag import DATA_DIR, UPLOAD_DIR, generate_answer, ingest_pdf, retrieve_context
from .schemas import AskRequest, MessageOut, SessionCreate, SessionOut

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        for path in sorted(DATA_DIR.rglob("*.pdf")):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if db.scalar(select(ProcessedFile).where(ProcessedFile.sha256 == digest)):
                continue
            try:
                pages, chunks = ingest_pdf(path)
                if chunks == 0:
                    logger.warning("Skipping %s: no extractable text found", path)
                    continue
                doc = db.scalar(select(Document).where(Document.filename == path.name))
                if doc is None:
                    doc = Document(filename=path.name, page_count=pages, chunk_count=chunks)
                    db.add(doc)
                else:
                    doc.page_count = pages
                    doc.chunk_count = chunks
                db.add(ProcessedFile(filename=path.name, sha256=digest))
                db.commit()
                logger.info("Indexed %s (%s pages, %s passages)", path.name, pages, chunks)
            except Exception:
                db.rollback()
                logger.exception("Could not index PDF %s", path)
    finally:
        db.close()
    yield


app = FastAPI(title="MedRAG API", version="1.0.0", description="Medical document question answering API")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "medrag-api"}


@app.get("/api/documents")
def list_documents(db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).order_by(Document.uploaded_at.desc())).all()
    return [{"id": d.id, "filename": d.filename, "pages": d.page_count, "chunks": d.chunk_count, "uploaded_at": d.uploaded_at} for d in docs]


@app.post("/api/documents", status_code=201)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    filename = Path(file.filename or "").name
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF file.")
    payload = await file.read()
    if not payload or len(payload) > 25 * 1024 * 1024:
        raise HTTPException(400, "PDF must be non-empty and smaller than 25 MB.")
    digest = hashlib.sha256(payload).hexdigest()
    existing = db.scalar(select(ProcessedFile).where(ProcessedFile.sha256 == digest))
    if existing:
        raise HTTPException(409, f"This PDF is already in your library as {existing.filename}.")
    path = UPLOAD_DIR / filename
    if path.exists():
        path = UPLOAD_DIR / f"{Path(filename).stem}-{digest[:8]}.pdf"
        filename = path.name
    path.write_bytes(payload)
    try:
        pages, chunks = ingest_pdf(path)
        if chunks == 0:
            raise ValueError("No readable text was found. Scanned PDFs need OCR before they can be indexed.")
        doc = Document(filename=filename, page_count=pages, chunk_count=chunks)
        db.add(doc)
        db.add(ProcessedFile(filename=filename, sha256=digest))
        db.commit()
        return {"id": doc.id, "filename": filename, "pages": pages, "chunks": chunks}
    except Exception as exc:
        db.rollback()
        path.unlink(missing_ok=True)
        raise HTTPException(500, f"Could not process PDF: {exc}") from exc


@app.get("/api/sessions", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db)):
    return db.scalars(select(ChatSession).order_by(ChatSession.created_at.desc())).all()


@app.post("/api/sessions", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, db: Session = Depends(get_db)):
    session = ChatSession(title=payload.title[:160] or "New conversation")
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@app.get("/api/sessions/{session_id}/messages", response_model=list[MessageOut])
def list_messages(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "Conversation not found.")
    return session.messages


@app.post("/api/sessions/{session_id}/messages", response_model=list[MessageOut])
def ask_question(session_id: int, payload: AskRequest, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "Conversation not found.")
    sources = retrieve_context(payload.question)
    if not sources:
        answer = "I couldn't find relevant information for this question in the indexed PDFs. Try rephrasing the question or asking about a topic covered in the library."
    else:
        try:
            answer = generate_answer(payload.question, sources)
        except Exception as exc:
            raise HTTPException(502, str(exc)) from exc
    if session.title == "New conversation":
        session.title = payload.question[:72]
    db.add_all([ChatMessage(session_id=session_id, role="user", content=payload.question), ChatMessage(session_id=session_id, role="assistant", content=answer, sources=[{"filename": s["filename"], "page": s.get("page")} for s in sources])])
    db.commit()
    db.refresh(session)
    return session.messages[-2:]
