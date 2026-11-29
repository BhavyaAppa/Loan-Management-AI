"""
memory_manager.py – Short-term session context + vector RAG retrieval
Loan Management System – Agentic AI
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from config.settings import settings

logger = logging.getLogger(__name__)


class SessionMemory:
    """
    In-process short-term memory for a single agent session.
    Stores the conversation history and intermediate variables.
    """

    def __init__(self, session_id: str):
        self.session_id = session_id
        self._store: Dict[str, Any] = {}
        self._messages: List[Dict[str, str]] = []

    def set(self, key: str, value: Any) -> None:
        self._store[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._store.get(key, default)

    def add_message(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})

    def get_messages(self) -> List[Dict[str, str]]:
        return list(self._messages)

    def clear(self) -> None:
        self._store.clear()
        self._messages.clear()

    def snapshot(self) -> Dict[str, Any]:
        return {"session_id": self.session_id, "store": dict(self._store), "message_count": len(self._messages)}


class VectorRAG:
    """
    Retrieval-Augmented Generation over the loan knowledge base.
    Supports ChromaDB (local) and Pinecone (cloud) backends.
    """

    def __init__(self):
        self._client = None
        self._collection = None
        self._backend = settings.VECTOR_STORE

    def _init_chroma(self) -> None:
        try:
            import chromadb
            self._client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
            self._collection = self._client.get_or_create_collection(
                name="loan_knowledge",
                metadata={"hnsw:space": "cosine"},
            )
            logger.info("ChromaDB initialised at %s", settings.CHROMA_PERSIST_DIR)
        except ImportError:
            logger.warning("chromadb not installed – RAG disabled. pip install chromadb")

    def _init_pinecone(self) -> None:
        try:
            from pinecone import Pinecone
            pc = Pinecone(api_key=settings.PINECONE_API_KEY)
            self._client = pc.Index(settings.PINECONE_INDEX)
            logger.info("Pinecone index '%s' connected", settings.PINECONE_INDEX)
        except ImportError:
            logger.warning("pinecone-client not installed – RAG disabled.")

    def initialise(self) -> None:
        if self._backend == "chroma":
            self._init_chroma()
        elif self._backend == "pinecone":
            self._init_pinecone()

    def add_documents(self, texts: List[str], metadata: Optional[List[Dict]] = None) -> None:
        """Index documents into the vector store."""
        if self._collection is None:
            logger.warning("RAG not initialised – skipping document indexing.")
            return
        ids = [str(uuid4()) for _ in texts]
        self._collection.add(
            documents=texts,
            metadatas=metadata or [{} for _ in texts],
            ids=ids,
        )
        logger.info("Indexed %d documents into vector store", len(texts))

    def search(self, query: str, n_results: int = 5) -> List[Dict[str, Any]]:
        """Retrieve top-k relevant documents for a query."""
        if self._collection is None:
            logger.warning("RAG not initialised – returning empty results.")
            return []
        try:
            results = self._collection.query(query_texts=[query], n_results=n_results)
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]
            return [
                {"text": doc, "metadata": meta, "relevance_score": 1 - dist}
                for doc, meta, dist in zip(docs, metas, distances)
            ]
        except Exception as exc:
            logger.error("RAG search failed: %s", exc)
            return []

    def search_knowledge_base(
        self,
        query: str,
        n_results: int = 5,
        user: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Tool-compatible wrapper for RAG search."""
        results = self.search(query, n_results)
        return {
            "query": query,
            "results": results,
            "result_count": len(results),
        }


# ── Memory factory ────────────────────────────────────────────

_session_memories: Dict[str, SessionMemory] = {}


def get_session_memory(session_id: str) -> SessionMemory:
    if session_id not in _session_memories:
        _session_memories[session_id] = SessionMemory(session_id)
    return _session_memories[session_id]


def clear_session_memory(session_id: str) -> None:
    _session_memories.pop(session_id, None)


# Singleton RAG
rag = VectorRAG()
