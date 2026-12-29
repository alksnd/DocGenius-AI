"""PDF text extraction, chunking and lightweight lexical retrieval."""
from io import BytesIO
import re
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def extract_pdf_pages(pdf_bytes: bytes) -> list[dict]:
    reader = PdfReader(BytesIO(pdf_bytes), strict=False)
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append({"page": number, "text": text})
    return pages


def build_chunks(pages: list[dict], chunk_size: int = 1200, overlap: int = 180) -> list[dict]:
    if chunk_size <= overlap:
        raise ValueError("chunk_size must be greater than overlap")
    chunks = []
    for page in pages:
        text = re.sub(r"\s+", " ", page["text"]).strip()
        start = 0
        while start < len(text):
            piece = text[start:start + chunk_size].strip()
            if piece:
                chunks.append({"page": page["page"], "text": piece})
            if start + chunk_size >= len(text):
                break
            start += chunk_size - overlap
    return chunks


def retrieve_chunks(question: str, chunks: list[dict], top_k: int = 5) -> list[dict]:
    if not chunks:
        return []
    corpus = [item["text"] for item in chunks]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=30000)
    matrix = vectorizer.fit_transform(corpus + [question])
    scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    indices = scores.argsort()[::-1][:min(top_k, len(chunks))]
    return [chunks[int(i)] for i in indices if scores[int(i)] > 0]
