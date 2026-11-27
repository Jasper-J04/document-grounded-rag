"""Rebuild both indices in isolation and compare to the warm evaluation indices."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from rag.benchmark import GOLD, PILOT, read_questions, write_json
from rag.index import ROOT, CorpusIndex
from rag.models import configured_clients

from scripts._experiment_paths import DATA


def verify_snapshot(path):
    checksums = (path / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    for entry in checksums:
        digest, relative = entry.split(maxsplit=1)
        if sha256((path / relative.lstrip("*")).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Snapshot digest differs: {relative}")
    return len(checksums)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    raw = ROOT / "data" / "raw"
    snapshots = {name: verify_snapshot(raw / name) for name in ("django/5.2.19", "flask/3.1.3")}
    clients, embedder = configured_clients()
    try:
        warm = CorpusIndex()
        warm_matrix = np.load(warm.vector_file(embedder), mmap_mode="r", allow_pickle=False)
        with TemporaryDirectory(prefix="rag-index-audit-") as directory:
            start = perf_counter()
            fresh = CorpusIndex(Path(directory))
            sparse_s = perf_counter() - start
            if warm.chunks != fresh.chunks or warm.fingerprint != fresh.fingerprint:
                raise ValueError("Rebuilt chunks differ from the evaluation index.")
            print(f"Fresh text index: {len(fresh.ids)} passages in {sparse_s:.2f} s", flush=True)
            start = perf_counter()
            rebuilt = fresh.build_vectors(embedder)
            dense_s = perf_counter() - start
            matrix = np.load(rebuilt, allow_pickle=False)
            max_difference = float(np.max(np.abs(matrix - warm_matrix)))
            cosines = (matrix * warm_matrix).sum(axis=1)
            checked = {}
            for dataset in (GOLD, PILOT):
                rows = read_questions(dataset, fresh)
                checked[dataset.stem] = {
                    "questions": len(rows), "by_category": dict(Counter(row["category"] for row in rows)),
                    "exact_evidence_quotes": sum(len(c["evidence"]) for row in rows for c in row["claims"]),
                }
            write_json(DATA / "index-audit.json", {
                "snapshot_checksums_verified": snapshots, "annotations_checked": checked,
                "corpus_sha256": fresh.fingerprint, "collections": fresh.collections,
                "passages": dict(Counter(chunk.framework for chunk in fresh.chunks.values())),
                "fresh_text_index_s": round(sparse_s, 3), "fresh_dense_index_s": round(dense_s, 3),
                "identical_chunk_text_and_locators": True, "vector_shape": list(matrix.shape),
                "minimum_old_new_cosine": float(cosines.min()), "maximum_element_delta": max_difference,
                "equal_within_1e-5": bool(np.allclose(matrix, warm_matrix, atol=1e-5, rtol=0)),
                "warm_index_files": {p.name: sha256(p.read_bytes()).hexdigest()
                                     for p in (warm.database, warm.vector_file(embedder))},
                "rebuilt_index_files": {p.name: sha256(p.read_bytes()).hexdigest() for p in (fresh.database, rebuilt)},
            })
            print(f"Fresh dense index: {matrix.shape} in {dense_s:.2f} s, min cosine {cosines.min():.8f}", flush=True)
    finally:
        for client in clients.values():
            client.client.close()
        embedder.client.close()


if __name__ == "__main__":
    main()
