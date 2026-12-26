"""Перегляд колекції без мережі: python -m kb.browse [-n 10]

Замінює `chroma browse`, який у chromadb 1.5.9 читає записи через Search API,
а локальний Chroma відповідає на нього 501 Not Implemented.
"""

import argparse

import chromadb


def main() -> None:
    from .config import load_config

    parser = argparse.ArgumentParser()
    parser.add_argument("-n", type=int, default=10, help="скільки записів показати")
    args = parser.parse_args()
    cfg = load_config()
    col = chromadb.PersistentClient(path=str(cfg.chroma_path)).get_collection(cfg.collection)
    space = col.configuration.get("hnsw", {}).get("space") if col.configuration else None
    print(f"collection: {col.name}  records: {col.count()}  space: {space}  metadata: {col.metadata}")
    data = col.get(limit=args.n, include=["documents", "metadatas", "embeddings"])
    for rid, doc, meta, emb in zip(data["ids"], data["documents"], data["metadatas"],
                                   data["embeddings"]):
        preview = doc.replace("\n", " ")[:60]
        print(f"{rid}\n    section: {meta.get('section')} | tags: {meta.get('tags')} | "
              f"dim: {len(emb)}\n    {preview}")


if __name__ == "__main__":
    main()
