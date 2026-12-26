"""Fetch the knowledge base chunks that best match a user message."""

from functools import lru_cache
from pathlib import Path

import chromadb
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings

CHROMA_DIR = Path(__file__).resolve().parents[1] / "data" / "chroma"

# These must match notebooks/02_ingest_knowledge_base.ipynb
COLLECTION_NAME = "bank_knowledge_base"
EMBEDDING_MODEL = "BAAI/bge-base-en-v1.5"

TOP_K = 5

@lru_cache(maxsize=1)
def get_vectorstore() -> Chroma:
    """Load the embedding model and open the collection (only on the first call)."""
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    # Raises if the collection is missing, instead of silently creating an empty one.
    client.get_collection(COLLECTION_NAME)
    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )
    return Chroma(
        client=client,
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
    )


def get_top_chunks(message: str, k: int = TOP_K) -> list[tuple[Document, float]]:
    """Return the k closest chunks as (document, distance); lower distance is closer."""
    return get_vectorstore().similarity_search_with_score(message, k=k)
