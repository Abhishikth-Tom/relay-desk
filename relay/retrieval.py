"""Versioned Markdown passages indexed as local TF-IDF vectors in Qdrant."""
from collections import Counter
from dataclasses import dataclass
from math import log
from pathlib import Path
import re

from qdrant_client import QdrantClient, models

from relay.security import INJECTION, normalize

POLICIES = Path(__file__).resolve().parents[1] / "policies"
STOP = set("a an are and as at by can company could do does for from have how i in into is it left me my of on or our please should that the their there this to up was what when where which who will with would you your".split())
EQUIVALENTS = {"vacations": "vacation", "holidays": "holiday", "expenses": "expense", "days": "day",
               "remotely": "remote", "working": "work", "reimbursements": "reimbursement",
               "carried": "carry", "carrying": "carry", "passwords": "password",
               "lose": "missing", "lost": "missing", "stolen": "missing", "laptops": "laptop", "licence": "license"}


@dataclass(frozen=True)
class Passage:
    id: str
    title: str
    section: str
    revision: str
    terms: tuple[str, ...]
    text: str

    def citation(self) -> dict[str, str]:
        return {
            "id": self.id,
            "title": self.title,
            "section": self.section,
            "revision": self.revision,
            "excerpt": self.text,
        }


def tokens(text: str) -> list[str]:
    return [EQUIVALENTS.get(word, word) for word in re.findall(r"[a-z0-9]+", text.casefold()) if word not in STOP]


def load_passages(directory: Path = POLICIES) -> list[Passage]:
    passages = []
    for file in sorted(directory.glob("*.md")):
        header, *sections = re.split(r"^## ", file.read_text(encoding="utf-8"), flags=re.M)
        title, metadata = header.strip().splitlines()
        revision = metadata.split("Revision ", 1)[1]
        for section in sections:
            heading, terms, body = section.split("\n", 2)
            number, label = heading.split(" ", 1)
            if INJECTION.search(normalize(body)):
                # Quarantine instruction-like policy content during indexing.
                continue
            passages.append(Passage(f"{file.stem}:{number}", title.removeprefix("# "), heading,
                                    revision, tuple(terms.removeprefix("Terms: ").strip().split(", ")),
                                    normalize(body.strip())))
    if not passages:
        raise ValueError("No policy passages were loaded")
    return passages


class PolicyIndex:
    def __init__(self, directory: Path = POLICIES):
        self.passages = load_passages(directory)
        corpus = [tokens(f"{p.section} {' '.join(p.terms)} {p.text}") for p in self.passages]
        freq = Counter(word for doc in corpus for word in set(doc))
        self.vocab = sorted(freq)
        self.weights = {word: 1 + log((1 + len(corpus)) / (1 + count)) for word, count in freq.items()}
        self.db = QdrantClient(":memory:")
        self.db.create_collection("policies", vectors_config=models.VectorParams(
            size=len(self.vocab), distance=models.Distance.COSINE
        ))
        self.db.upsert("policies", [
            models.PointStruct(id=index, vector=self.vector(doc), payload=passage.citation())
            for index, (doc, passage) in enumerate(zip(corpus, self.passages, strict=True))
        ])

    def vector(self, words: list[str]) -> list[float]:
        counts = Counter(words)
        return [(1 + log(counts[word])) * self.weights[word] if counts[word] else 0.0 for word in self.vocab]

    def search(self, question: str) -> list[tuple[Passage, float]]:
        words = tokens(question)
        searchable = " " + " ".join(words) + " "
        vector = self.vector(words)
        if not any(vector):
            return []
        results = self.db.query_points("policies", query=vector, limit=min(8, len(self.passages))).points
        candidates = []
        for point in results:
            passage = self.passages[int(point.id)]
            matches = [len(alias.split()) for term in passage.terms if
                       (alias := " ".join(tokens(term))) and f" {alias} " in searchable]
            if matches and point.score >= 0.14:
                candidates.append((passage, float(point.score), max(matches)))
        if not candidates:
            return []
        strongest = max(match for _, _, match in candidates)
        candidates.sort(key=lambda item: (item[2], item[1]), reverse=True)
        return [(passage, score) for passage, score, match in candidates
                if match >= strongest - 1][:3]
