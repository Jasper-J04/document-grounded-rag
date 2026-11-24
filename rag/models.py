import hashlib
import os
from dataclasses import dataclass
from threading import Lock
from time import perf_counter
from urllib.parse import urlsplit

import httpx
import numpy as np


LOCAL_MODEL = "qwen3-4b-instruct-2507-q4-k-m"
EMBED_MODEL = "nomic-embed-text-v1.5"
EMBED_REVISION = "f7af6f66802f4df86eda10fe9bbcfc75c39562bed48ef6ace719a251cf1c2fdb"


class ServiceError(RuntimeError):
    def __init__(self, message: str, output: dict | None = None):
        super().__init__(message)
        self.output = output


def validate_base_url(value: str, local: bool) -> str:
    url = urlsplit(value)
    if url.username or url.password or url.query or url.fragment or not url.hostname:
        raise ValueError("Model base URL must be a service URL without credentials or a query.")
    if local:
        if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Local model services use HTTP loopback addresses.")
    elif url.scheme != "https":
        raise ValueError("Hosted model services use HTTPS.")
    return value.rstrip("/")


@dataclass
class Completion:
    model: str
    content: str
    finish_reason: str
    prompt_tokens: int | None
    completion_tokens: int | None
    elapsed_ms: float


class ChatClient:
    def __init__(
        self, name: str, url: str, model: str, key: str = "", max_calls: int | None = None,
        transport=None,
    ):
        self.name = name
        self.model = model
        self.url = validate_base_url(url, local=name == "local")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        self.client = httpx.Client(
            headers=headers, timeout=httpx.Timeout(180.0, connect=4.0),
            trust_env=name != "local", transport=transport, follow_redirects=False,
        )
        self.max_calls = max_calls
        self.calls = 0
        self._budget = Lock()

    def ready(self) -> bool:
        if self.name == "hosted":
            return True
        try:
            response = self.client.get(f"{self.url}/models", timeout=1.5)
            return response.is_success and any(row.get("id") == self.model for row in response.json()["data"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return False

    def complete(self, messages: list[dict], schema: dict, name: str, max_tokens: int) -> Completion:
        with self._budget:
            if self.max_calls is not None and self.calls >= self.max_calls:
                raise ServiceError("The hosted call limit for this app run has been reached.")
            self.calls += 1
        limit_field = "max_tokens" if self.name == "local" else "max_completion_tokens"
        response_format = (
            {"type": "json_object"} if self.name == "local"
            else {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}
        )
        request = {
            "model": self.model, "messages": messages, "temperature": 0, limit_field: max_tokens,
            "response_format": response_format,
        }
        started = perf_counter()
        try:
            response = self.client.post(f"{self.url}/chat/completions", json=request)
            if not response.is_success:
                raise ServiceError(f"The {self.name} model returned HTTP {response.status_code}.",
                                   {"http_status": response.status_code})
            payload = response.json()
            choice = payload["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("missing model content")
            usage = payload.get("usage") or {}
            return Completion(
                payload.get("model") or self.model, content, choice.get("finish_reason") or "unknown",
                usage.get("prompt_tokens"), usage.get("completion_tokens"),
                round((perf_counter() - started) * 1000, 2),
            )
        except httpx.TimeoutException as error:
            raise ServiceError(f"The {self.name} model timed out.") from error
        except httpx.RequestError as error:
            raise ServiceError(f"The {self.name} model could not be reached.") from error
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise ServiceError(f"The {self.name} model returned an unreadable response.") from error


class Embedder:
    model = EMBED_MODEL

    def __init__(self, url: str):
        self.url = validate_base_url(url, local=True)
        self.client = httpx.Client(timeout=httpx.Timeout(90.0, connect=3.0), trust_env=False)
        self.fingerprint = hashlib.sha256(f"{self.model}:{EMBED_REVISION}:search-prefix-v1".encode()).hexdigest()[:16]

    def encode(self, texts: list[str], query: bool) -> np.ndarray:
        prefix = "search_query: " if query else "search_document: "
        try:
            response = self.client.post(
                f"{self.url}/embeddings",
                json={"model": self.model, "input": [prefix + text for text in texts]},
            )
            if not response.is_success:
                raise ServiceError(f"The embedding service returned HTTP {response.status_code}.",
                                   {"http_status": response.status_code})
            rows = sorted(response.json()["data"], key=lambda item: item["index"])
            if [item["index"] for item in rows] != list(range(len(texts))):
                raise ValueError("embedding count mismatch")
            vectors = np.array([item["embedding"] for item in rows], dtype=np.float32)
            if vectors.ndim != 2 or not np.isfinite(vectors).all():
                raise ValueError("invalid embedding shape")
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if np.any(norms == 0):
                raise ValueError("empty embedding")
            return vectors / norms
        except httpx.RequestError as error:
            raise ServiceError("The local embedding service could not be reached.") from error
        except (KeyError, TypeError, ValueError) as error:
            raise ServiceError("The embedding service returned an unreadable response.") from error


def configured_clients() -> tuple[dict[str, ChatClient], Embedder]:
    clients = {"local": ChatClient(
        "local", os.getenv("RAG_LOCAL_BASE_URL", "http://127.0.0.1:8081/v1"),
        os.getenv("RAG_LOCAL_MODEL", LOCAL_MODEL),
    )}
    settings = [os.getenv(name) for name in ("RAG_HOSTED_BASE_URL", "RAG_HOSTED_MODEL", "RAG_HOSTED_API_KEY")]
    if all(settings):
        budget = os.getenv("RAG_HOSTED_MAX_CALLS")
        clients["hosted"] = ChatClient("hosted", *settings, max_calls=int(budget) if budget else None)
    return clients, Embedder(os.getenv("RAG_EMBED_BASE_URL", "http://127.0.0.1:8082/v1"))
