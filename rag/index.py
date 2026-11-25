import hashlib
import json
import re
import sqlite3
from dataclasses import asdict, dataclass
from itertools import islice, zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".rag"
CORPUS = ROOT / "data" / "corpus.json"
SOURCES = ROOT / "data" / "sources.json"
SCOPES = ("django", "flask")
METHODS = ("bm25", "dense", "rrf")
TOP_K = (3, 5, 8)
CANDIDATES = 30
RRF_CONSTANT = 60
CHUNKER_VERSION = "rst-line-v1"
STOP_WORDS = set(
    "a an and are as at be can could did do does for from had has have how i in is it me of on or "
    "should that the their them then there they this to use using was were what when where which "
    "who why will with would you your both each default example documentation manual".split()
)


@dataclass(frozen=True)
class Chunk:
    id: str
    framework: str
    version: str
    path: str
    section: str
    start_line: int
    end_line: int
    text: str
    source_url: str


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float

    def public(self, rank: int) -> dict:
        return {"evidence_id": f"S{rank}", "rank": rank, "score": round(self.score, 6), **asdict(self.chunk)}


def sections(lines: list[str], initial: str):
    begin, heading = 0, initial
    for i in range(1, len(lines)):
        title = lines[i - 1]
        if not title or title != title.strip() or title.startswith(".."):
            continue
        if not re.fullmatch(r"([=~^*+-])\1{2,}", lines[i]) or len(lines[i]) < len(title):
            continue
        if i - 1 > begin:
            yield begin, i - 1, heading
        begin, heading = i - 1, title
    yield begin, len(lines), heading


def spans(lines: list[str], begin: int, end: int, target: int, overlap: int):
    counts = [max(1, len(re.findall(r"\w+|[^\w\s]", line))) for line in lines]
    start = begin
    while start < end:
        while start < end and not lines[start].strip():
            start += 1
        if start == end:
            break
        stop, tokens, boundary = start, 0, start
        while stop < end and (stop == start or tokens + counts[stop] <= target):
            tokens += counts[stop]
            if not lines[stop].strip() and tokens >= target * 0.58:
                boundary = stop
            stop += 1
        if stop < end and boundary > start:
            stop = boundary
        last = stop
        while last > start and not lines[last - 1].strip():
            last -= 1
        if last > start:
            yield start + 1, last, "\n".join(lines[start:last])
        if stop == end:
            break
        anchor, tokens = stop, 0
        while anchor > start + 1 and tokens < overlap:
            anchor -= 1
            tokens += counts[anchor]
        start = anchor


class CorpusIndex:
    def __init__(self, state: Path = STATE):
        self.state = state
        self.state.mkdir(parents=True, exist_ok=True)
        config = json.loads(CORPUS.read_text(encoding="utf-8"))
        snapshots = {item["framework"]: item for item in json.loads(SOURCES.read_text(encoding="utf-8"))["snapshots"]}
        self.collections = {
            framework: {"version": snapshots[framework]["version"], "documents": len(config["documents"][framework])}
            for framework in SCOPES
        }
        fingerprint = hashlib.sha256(CORPUS.read_bytes() + SOURCES.read_bytes() + CHUNKER_VERSION.encode())
        inputs = []
        for framework, documents in config["documents"].items():
            snapshot = snapshots[framework]
            for document in documents:
                path = ROOT / "data" / snapshot["snapshot_path"] / document
                contents = path.read_bytes()
                fingerprint.update(contents)
                inputs.append((framework, snapshot, document, path, contents.decode("utf-8").splitlines()))
        self.fingerprint = fingerprint.hexdigest()
        self.database = self.state / f"index-{self.fingerprint[:16]}.sqlite3"
        if not self.database.exists():
            self._create(inputs, config)
        with sqlite3.connect(self.database) as db:
            self.chunks = {row[0]: Chunk(*row) for row in db.execute("SELECT * FROM chunks ORDER BY id")}
        self.ids = list(self.chunks)
        self.positions = {key: i for i, key in enumerate(self.ids)}
        self.scope_positions = {
            scope: np.array([self.positions[c.id] for c in self.chunks.values() if c.framework == scope], dtype=int)
            for scope in SCOPES
        }
        self._vectors = None
        self._vectors_path = None

    def _create(self, inputs, config):
        with TemporaryDirectory(dir=self.state) as staging:
            path = Path(staging) / "index.sqlite3"
            db = sqlite3.connect(path)
            try:
                db.execute(
                    "CREATE TABLE chunks (id TEXT PRIMARY KEY, framework TEXT, version TEXT, path TEXT, "
                    "section TEXT, start_line INTEGER, end_line INTEGER, text TEXT, source_url TEXT)"
                )
                db.execute(
                    "CREATE VIRTUAL TABLE search USING fts5(text, section, path, "
                    "content='chunks', content_rowid='rowid', tokenize='unicode61')"
                )
                for framework, snapshot, document, source, lines in inputs:
                    for begin, end, heading in sections(lines, source.stem):
                        for low, high, body in spans(lines, begin, end, config["target_tokens"], config["overlap_tokens"]):
                            identifier = hashlib.sha256(
                                f'{snapshot["commit"]}:{document}:{low}:{high}'.encode()
                            ).hexdigest()[:20]
                            source_url = f'{snapshot["source_permalink_prefix"]}{quote(document)}#L{low}-L{high}'
                            db.execute(
                                "INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?)",
                                (identifier, framework, snapshot["version"], source.relative_to(ROOT).as_posix(),
                                 heading, low, high, body, source_url),
                            )
                db.execute("INSERT INTO search(search) VALUES ('rebuild')")
                db.commit()
            finally:
                db.close()
            path.replace(self.database)

    def vector_file(self, embedder) -> Path:
        return self.state / f"vectors-{self.fingerprint[:16]}-{embedder.fingerprint}.npy"

    def build_vectors(self, embedder) -> Path:
        target = self.vector_file(embedder)
        if target.is_file():
            self._load_vectors(embedder)
            return target
        batches = []
        for i in range(0, len(self.ids), 5):
            entries = [self.chunks[key] for key in self.ids[i:i + 5]]
            batch = [f"{c.section}\n{c.text}" for c in entries]
            batches.append(embedder.encode(batch, query=False))
        matrix = np.concatenate(batches, axis=0)
        with TemporaryDirectory(dir=self.state) as staging:
            temporary = Path(staging) / "vectors.npy"
            np.save(temporary, matrix, allow_pickle=False)
            temporary.replace(target)
        self._load_vectors(embedder)
        return target

    def _load_vectors(self, embedder):
        file = self.vector_file(embedder)
        if self._vectors is None or self._vectors_path != file:
            matrix = np.load(file, mmap_mode="r", allow_pickle=False)
            if matrix.ndim != 2 or matrix.shape[0] != len(self.ids):
                raise ValueError("Embedding index differs from the current corpus.")
            self._vectors = matrix
            self._vectors_path = file
        return self._vectors

    def bm25(self, question: str, framework: str, limit: int) -> list[Hit]:
        tokens = re.findall(r"[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*", question.lower())
        terms = list(dict.fromkeys(word for word in tokens if word not in STOP_WORDS and len(word) > 1))
        if not terms:
            return []
        query = " OR ".join(f'"{term}"' for term in terms[:45])
        with sqlite3.connect(self.database) as db:
            rows = db.execute(
                "SELECT c.id, bm25(search, 1.0, 2.1, 0.1) AS score FROM search "
                "JOIN chunks AS c ON c.rowid = search.rowid "
                "WHERE search MATCH ? AND c.framework = ? ORDER BY score, c.id LIMIT ?",
                (query, framework, limit),
            )
            return [Hit(self.chunks[key], -score) for key, score in rows]

    def retrieve(self, question: str, scope: str, method: str, k: int, embedder=None, query_vector=None) -> list[Hit]:
        if method not in METHODS or scope not in (*SCOPES, "both") or k not in TOP_K:
            raise ValueError("Invalid retrieval setting.")
        matrix = None
        if method != "bm25":
            matrix = self._load_vectors(embedder)
            if query_vector is None:
                query_vector = embedder.encode([question], query=True)[0]

        def ranked(framework):
            sparse = self.bm25(question, framework, CANDIDATES) if method != "dense" else []
            if method == "bm25":
                return sparse
            positions = self.scope_positions[framework]
            scores = matrix[positions] @ query_vector
            indices = np.argsort(-scores, kind="stable")[:CANDIDATES]
            dense = [Hit(self.chunks[self.ids[positions[i]]], float(scores[i])) for i in indices]
            if method == "dense":
                return dense
            combined: dict[str, float] = {}
            for matches in (sparse, dense):
                for rank, hit in enumerate(matches, 1):
                    combined[hit.chunk.id] = combined.get(hit.chunk.id, 0.0) + 1.0 / (RRF_CONSTANT + rank)
            keys = sorted(combined, key=lambda key: (-combined[key], key))
            return [Hit(self.chunks[key], combined[key]) for key in keys]

        if scope != "both":
            return ranked(scope)[:k]
        alternating = (hit for pair in zip_longest(*(ranked(framework) for framework in SCOPES)) for hit in pair if hit)
        return list(islice(alternating, k))
