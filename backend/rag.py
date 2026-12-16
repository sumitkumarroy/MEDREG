import os
import re
from functools import lru_cache
from pathlib import Path

import chromadb
import fitz
from sentence_transformers import SentenceTransformer


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", str(BASE_DIR / "chroma_db")))


@lru_cache(maxsize=1)
def get_embedding_model():
    return SentenceTransformer(os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"))


@lru_cache(maxsize=1)
def get_collection():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client.get_or_create_collection(name="medical_papers")


def split_text(text: str, size: int = 1000, overlap: int = 120) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    step = size - overlap
    return [cleaned[i:i + size] for i in range(0, len(cleaned), step) if len(cleaned[i:i + size]) > 100]


def ingest_pdf(path: Path) -> tuple[int, int]:
    doc = fitz.open(path)
    chunks: list[str] = []
    metadatas: list[dict] = []
    ids: list[str] = []
    for page_number, page in enumerate(doc, start=1):
        for chunk_number, chunk in enumerate(split_text(page.get_text())):
            chunks.append(chunk)
            metadatas.append({"source": path.name, "page": page_number})
            ids.append(f"{path.stem}-{page_number}-{chunk_number}")
    if chunks:
        embeddings = get_embedding_model().encode(chunks).tolist()
        get_collection().upsert(ids=ids, documents=chunks, metadatas=metadatas, embeddings=embeddings)
    return len(doc), len(chunks)


def retrieve_context(question: str, limit: int = 5) -> list[dict]:
    collection = get_collection()
    if collection.count() == 0:
        return []
    embedding = get_embedding_model().encode([question]).tolist()
    result = collection.query(
        query_embeddings=embedding,
        n_results=min(limit, collection.count()),
        include=["documents", "metadatas"],
    )
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    return [
        {"text": text, "filename": meta.get("source", "Unknown document"), "page": meta.get("page")}
        for text, meta in zip(documents, metadatas)
    ]


def generate_answer(question: str, sources: list[dict]) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to the backend .env file to enable answers.")
    import google.generativeai as genai

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    context = "\n\n".join(f"[{item['filename']}, page {item.get('page')}]: {item['text']}" for item in sources[:4])
    prompt = f"You are a medical literature assistant. Answer only from the supplied documents. If they do not contain relevant information or enough evidence, clearly say that the indexed documents do not answer the question. Cite each factual claim inline using [filename, page]. This is educational information, not medical advice.\n\nDocuments:\n{context or 'No relevant passages were found in the indexed documents.'}\n\nQuestion: {question}"
    response = model.generate_content(prompt)
    return (response.text or "I could not generate an answer from the available documents.").strip()
