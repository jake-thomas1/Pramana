from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib import parse, request
from urllib.error import HTTPError, URLError

import numpy as np

from powermind_rag.rate_limit import NVIDIA_RATE_LIMITER


class DenseEmbedder:
    """NVIDIA-hosted dense embedder.

    The class name is kept so the rest of the service does not need to care
    whether embeddings are local or remote. It now makes only NVIDIA API calls.
    """

    def __init__(
        self,
        model_name: str,
        device: str = "api",
        api_key: str | None = None,
        base_url: str = "https://integrate.api.nvidia.com/v1",
        batch_size: int = 16,
        timeout_seconds: int = 120,
    ):
        if not api_key:
            raise RuntimeError(
                "NVIDIA_KEY, NVIDIA_API_KEY, or NVIDIA_NIM_API_KEY is required for embeddings."
            )
        self.model_name = model_name
        self.device = "nvidia-api"
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.batch_size = max(1, batch_size)
        self.timeout_seconds = timeout_seconds
        self._dimension: int | None = None

    def encode(self, texts: list[str]) -> np.ndarray:
        return self.encode_passages(texts)

    def encode_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed(texts, input_type="passage")

    def encode_queries(self, texts: list[str]) -> np.ndarray:
        return self._embed(texts, input_type="query")

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            self._dimension = int(self.encode(["dimension probe"]).shape[1])
        return self._dimension

    def _embed(self, texts: list[str], input_type: str) -> np.ndarray:
        if not texts:
            return np.asarray([], dtype="float32")

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            vectors.extend(self._embed_batch(batch, input_type=input_type))
        matrix = np.asarray(vectors, dtype="float32")
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.maximum(norms, 1e-12)

    def _embed_batch(self, texts: list[str], input_type: str) -> list[list[float]]:
        payload = {
            "model": self.model_name,
            "input": texts,
            "input_type": input_type,
            "truncate": "END",
            "encoding_format": "float",
        }
        req = request.Request(
            f"{self.base_url}/embeddings",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        NVIDIA_RATE_LIMITER.wait()
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"NVIDIA embedding {self.model_name} request failed with HTTP {exc.code}: {body}"
            ) from exc
        except URLError as exc:
            raise RuntimeError(
                f"NVIDIA embedding {self.model_name} request failed: {exc.reason}"
            ) from exc

        items = sorted(data.get("data", []), key=lambda item: int(item.get("index", 0)))
        vectors = [item.get("embedding") for item in items]
        if len(vectors) != len(texts) or not all(isinstance(vector, list) for vector in vectors):
            raise RuntimeError(f"NVIDIA embedding {self.model_name} returned malformed data: {data}")
        return vectors


class GeminiEmbedder(DenseEmbedder):
    """Gemini-hosted dense embedder with the same interface as DenseEmbedder."""

    MAX_ATTEMPTS = 6

    def __init__(
        self,
        model_name: str,
        api_keys: tuple[str, ...],
        batch_size: int = 50,
        timeout_seconds: int = 120,
    ):
        if not api_keys:
            raise RuntimeError(
                "GEMINI_API_KEY_1 (or GEMINI_API_KEY) is required for embeddings when "
                "POWERMIND_EMBEDDING_PROVIDER=gemini."
            )
        super().__init__(
            model_name,
            api_key=api_keys[0],
            base_url="https://generativelanguage.googleapis.com/v1beta",
            batch_size=min(batch_size, 100),
            timeout_seconds=timeout_seconds,
        )
        self.device = "gemini-api"
        self.api_keys = api_keys

    def _embed_batch(self, texts: list[str], input_type: str) -> list[list[float]]:
        # gemini-embedding-2 takes the retrieval task as a prefix, not a parameter.
        prefix = "task: search result | query: " if input_type == "query" else "title: none | text: "
        payload = {
            "requests": [
                {
                    "model": f"models/{self.model_name}",
                    "content": {"parts": [{"text": prefix + text}]},
                }
                for text in texts
            ]
        }
        url = f"{self.base_url}/models/{parse.quote(self.model_name, safe='')}:batchEmbedContents"
        for attempt in range(self.MAX_ATTEMPTS):
            req = request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "x-goog-api-key": self.api_keys[attempt % len(self.api_keys)],
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with request.urlopen(req, timeout=self.timeout_seconds) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                error = f"HTTP {exc.code}: {body}"
                # A used-up daily quota will not recover by waiting a few seconds.
                retryable = exc.code in {429, 500, 502, 503, 504} and "PerDay" not in body
                match = re.search(r'"retryDelay":\s*"(\d+)', body)
                delay = int(match.group(1)) + 1 if match else 2 ** (attempt + 1)
            except (URLError, TimeoutError) as exc:
                error, retryable, delay = str(exc), True, 2 ** (attempt + 1)
            if not retryable or attempt == self.MAX_ATTEMPTS - 1:
                raise RuntimeError(f"Gemini embedding {self.model_name} request failed: {error}")
            time.sleep(min(delay, 60))

        vectors = [item.get("values") for item in data.get("embeddings", [])]
        if len(vectors) != len(texts) or not all(vectors):
            raise RuntimeError(f"Gemini embedding {self.model_name} returned malformed data.")
        return vectors


class LocalEmbedder(DenseEmbedder):
    """Dense embedder that runs on the CPU: no API key, quota, or network once downloaded."""

    def __init__(self, model_name: str, batch_size: int = 16):
        from fastembed import TextEmbedding

        cache_dir = os.getenv("FASTEMBED_CACHE_PATH") or str(Path.home() / ".cache" / "fastembed")
        self.model = TextEmbedding(model_name, cache_dir=cache_dir)
        self.model_name = model_name
        self.device = "cpu"
        self.batch_size = batch_size
        self._dimension = None

    def _embed_batch(self, texts: list[str], input_type: str) -> list[list[float]]:
        embed = self.model.query_embed if input_type == "query" else self.model.embed
        return [vector.tolist() for vector in embed(texts, batch_size=self.batch_size)]
