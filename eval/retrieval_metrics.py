"""Measure recall and MRR of the app's vector search on the questions in questions.jsonl.

Run from the project root:  uv run python eval/retrieval_metrics.py

Each question lists the facts needed to answer it ("evidence"). Each fact lists the places it can
be found, as a source file and a piece of its text; retrieving any one of them finds the fact.
Matching on text rather than chunk ids keeps the labels valid if the knowledge base is re-chunked.

recall@k = facts found in the top k chunks / facts needed, averaged over the questions.
MRR@5    = 1 / rank of the first chunk holding any needed fact (0 if not in the top 5), averaged.
"""

import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent / "src"))

from retriever import TOP_K, get_top_chunks, get_vectorstore

KS = sorted({1, 3, TOP_K, 10})


def holds(doc, fact) -> bool:
    """True if the chunk is one of the places where this fact can be found."""
    return any(doc.metadata["source"] == place["source"] and place["text"] in doc.page_content for place in fact)


def check_labels(questions):
    """Stop if a fact matches no stored chunk, which would look like a retrieval miss."""
    stored = get_vectorstore().get()
    chunks = list(zip(stored["documents"], stored["metadatas"]))
    for item in questions:
        for fact in item["evidence"]:
            if not any(p["source"] == meta["source"] and p["text"] in text for p in fact for text, meta in chunks):
                raise SystemExit(f"{item['id']}: no chunk in Chroma contains {fact}")


def main():
    with open(EVAL_DIR / "questions.jsonl", encoding="utf-8") as file:
        questions = [json.loads(line) for line in file if line.strip()]
    check_labels(questions)

    recalls = {k: [] for k in KS}
    reciprocal_ranks = []
    print(f"{'id':<5}{'first hit':<11}question")
    for item in questions:
        docs = [doc for doc, _ in get_top_chunks(item["question"], k=max(KS))]
        facts = item["evidence"]
        for k in KS:
            found = sum(any(holds(doc, fact) for doc in docs[:k]) for fact in facts)
            recalls[k].append(found / len(facts))
        rank = next((i for i, doc in enumerate(docs, 1) if any(holds(doc, fact) for fact in facts)), None)
        reciprocal_ranks.append(1 / rank if rank and rank <= TOP_K else 0)
        print(f"{item['id']:<5}{rank or 'miss':<11}{item['question']}")
        if recalls[TOP_K][-1] < 1:
            print(f"     not all facts in the top {TOP_K}. Retrieved:", [doc.metadata["chunk_id"] for doc in docs[:TOP_K]])

    print(f"\n{len(questions)} questions")
    for k in KS:
        note = "  <- what the app uses" if k == TOP_K else ""
        print(f"recall@{k:<3}{sum(recalls[k]) / len(questions):.3f}{note}")
    print(f"MRR@{TOP_K:<6}{sum(reciprocal_ranks) / len(questions):.3f}")


if __name__ == "__main__":
    main()
