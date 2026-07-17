import hashlib
import math
import re
from collections import Counter

_LATIN_TOKEN = re.compile(r"[a-z0-9]+")
_CHINESE_SEQUENCE = re.compile(r"[\u4e00-\u9fff]+")


def tokenize_multilingual(text: str) -> list[str]:
    normalized = text.casefold()
    tokens = _LATIN_TOKEN.findall(normalized)
    for sequence in _CHINESE_SEQUENCE.findall(normalized):
        tokens.extend(sequence)
        tokens.extend(sequence[index : index + 2] for index in range(len(sequence) - 1))
    return tokens


class HashingMultilingualEmbedder:
    model_id = "hashing_multilingual_v1"

    def __init__(self, dimensions: int = 256) -> None:
        if dimensions < 32:
            raise ValueError("embedding dimensions must be at least 32")
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        counts = Counter(tokenize_multilingual(text))
        for token, count in counts.items():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * (1.0 + math.log(count))
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector

    def fts_text(self, text: str) -> str:
        return " ".join(tokenize_multilingual(text))

    def fts_query(self, query: str) -> str:
        tokens = list(dict.fromkeys(tokenize_multilingual(query)))
        return " OR ".join(f'"{token}"' for token in tokens)
