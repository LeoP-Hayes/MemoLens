from dataclasses import dataclass
from typing import Any, Protocol


class VectorIndexUnavailable(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class VectorHit:
    event_id: str
    score: float


class VectorIndex(Protocol):
    backend_name: str

    def search(
        self, query_vector: list[float], top_k: int, allowed_ids: set[str]
    ) -> list[VectorHit]: ...


class PythonCosineIndex:
    backend_name = "python_cosine"

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors

    def search(
        self, query_vector: list[float], top_k: int, allowed_ids: set[str]
    ) -> list[VectorHit]:
        hits = [
            VectorHit(
                event_id=event_id,
                score=sum(left * right for left, right in zip(query_vector, vector, strict=True)),
            )
            for event_id, vector in self.vectors.items()
            if event_id in allowed_ids
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.event_id))
        return hits[:top_k]


class FaissFlatIndex:
    backend_name = "faiss_flat_ip"

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        try:
            import faiss  # type: ignore[import-not-found]
            import numpy  # type: ignore[import-not-found]
        except ImportError as exc:
            raise VectorIndexUnavailable("FAISS dependencies are not installed") from exc
        self._numpy = numpy
        self.event_ids = sorted(vectors)
        dimensions = len(next(iter(vectors.values()), []))
        if not dimensions:
            self.index = None
            return
        matrix = numpy.asarray([vectors[event_id] for event_id in self.event_ids], dtype="float32")
        self.index = faiss.IndexFlatIP(dimensions)
        self.index.add(matrix)

    def search(
        self, query_vector: list[float], top_k: int, allowed_ids: set[str]
    ) -> list[VectorHit]:
        if self.index is None:
            return []
        query = self._numpy.asarray([query_vector], dtype="float32")
        scores, positions = self.index.search(query, len(self.event_ids))
        hits: list[VectorHit] = []
        for score, position in zip(scores[0], positions[0], strict=True):
            if position < 0:
                continue
            event_id = self.event_ids[int(position)]
            if event_id in allowed_ids:
                hits.append(VectorHit(event_id=event_id, score=float(score)))
            if len(hits) == top_k:
                break
        return hits


def build_vector_index(preference: str, documents: list[dict[str, Any]]) -> VectorIndex:
    vectors = {document["event_id"]: document["embedding"] for document in documents}
    if preference == "disabled":
        raise VectorIndexUnavailable("vector search is disabled")
    if preference == "python":
        return PythonCosineIndex(vectors)
    if preference == "faiss":
        return FaissFlatIndex(vectors)
    if preference == "auto":
        try:
            return FaissFlatIndex(vectors)
        except VectorIndexUnavailable:
            return PythonCosineIndex(vectors)
    raise VectorIndexUnavailable(f"unknown vector backend: {preference}")
