"""ChromaDB vector store for evidence-grounded retrieval (RAG).

Every source is split into overlapping passages, embedded, and stored in a
per-project collection. Each passage carries metadata
(project_id, citation_number, url, title) that links back to the `sources`
table, where (project_id, citation_number) is unique.

The verification agent queries this store to find evidence for a claim in
*other* sources, so verification relies on retrieved text, not on model memory.
"""
import logging
import threading
from dataclasses import dataclass

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class Passage:
    citation_number: int
    text: str
    distance: float
    url: str = ""
    title: str = ""


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> list[str]:
    """Split text into overlapping chunks, preferring paragraph boundaries."""
    text = text.strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        while len(para) > chunk_size:  # very long paragraph: hard split
            head, para = para[:chunk_size], para[chunk_size - overlap :]
            if current:
                chunks.append(current)
                current = ""
            chunks.append(head)
        if len(current) + len(para) + 1 <= chunk_size:
            current = f"{current}\n{para}" if current else para
        else:
            if current:
                chunks.append(current)
            tail = current[-overlap:] if current else ""
            current = f"{tail}\n{para}" if tail else para
    if current:
        chunks.append(current)
    return chunks


class VectorStore:
    def __init__(self) -> None:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        settings = get_settings()
        self._client = chromadb.PersistentClient(
            path=settings.chroma_path, settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._embedding_fn = self._make_embedding_fn(settings)
        self._lock = threading.Lock()

    @staticmethod
    def _make_embedding_fn(settings):
        from chromadb.utils import embedding_functions

        if settings.embedding_backend == "sentence-transformers":
            # Requires `pip install sentence-transformers` (pulls in PyTorch).
            return embedding_functions.SentenceTransformerEmbeddingFunction(model_name=settings.embedding_model)
        # Default: the same all-MiniLM-L6-v2 model, run through ONNX (no PyTorch needed).
        return embedding_functions.DefaultEmbeddingFunction()

    def _collection(self, project_id: int):
        return self._client.get_or_create_collection(
            name=f"project_{project_id}",
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def add_source(self, project_id: int, source: dict) -> int:
        chunks = chunk_text(source.get("content") or "")
        if not chunks:
            return 0
        n = source["id"]
        with self._lock:
            self._collection(project_id).upsert(
                ids=[f"s{n}_p{i}" for i in range(len(chunks))],
                documents=chunks,
                metadatas=[
                    {
                        "project_id": project_id,
                        "citation_number": n,
                        "url": source.get("url", ""),
                        "title": (source.get("title") or "")[:300],
                    }
                    for _ in chunks
                ],
            )
        return len(chunks)

    def query(self, project_id: int, text: str, k: int = 5) -> list[Passage]:
        with self._lock:
            col = self._collection(project_id)
            count = col.count()
            if count == 0:
                return []
            res = col.query(query_texts=[text], n_results=min(k, count))
        passages = []
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            passages.append(
                Passage(
                    citation_number=int(meta["citation_number"]),
                    text=doc,
                    distance=float(dist),
                    url=meta.get("url", ""),
                    title=meta.get("title", ""),
                )
            )
        return passages

    def delete_project(self, project_id: int) -> None:
        with self._lock:
            try:
                self._client.delete_collection(f"project_{project_id}")
            except Exception:  # noqa: BLE001 - collection may not exist
                pass
