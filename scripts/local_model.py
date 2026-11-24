"""Install the pinned CPU runtime and serve the local Qwen3 checkpoint."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


CACHE = Path(__file__).resolve().parents[1] / ".local-model"
RUNTIME = "llama-b12359"
RUNTIME_ARCHIVE = f"{RUNTIME}-bin-ubuntu-x64.tar.gz"
RUNTIME_SHA256 = "0bc1f091e8916102b6d8f2cf944233a620e90a0f856c72d0ce41150c65c2e72e"
SERVER = CACHE / RUNTIME / "llama-server"

MODEL = CACHE / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
MODEL_SHA256 = "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"
MODEL_ALIAS = "qwen3-4b-instruct-2507-q4-k-m"
EMBEDDING_MODEL = CACHE / "nomic-embed-text-v1.5.f16.gguf"
EMBEDDING_SHA256 = "f7af6f66802f4df86eda10fe9bbcfc75c39562bed48ef6ace719a251cf1c2fdb"
EMBEDDING_LICENSE_SHA256 = "609e2cb599f84aaa41d8ef29d8fdb04d164fab22e8d9292ca34a599d0f56a338"
EMBEDDING_ALIAS = "nomic-embed-text-v1.5"


def verify_file(path: Path, expected_sha256: str) -> None:
    with path.open("rb") as artifact:
        actual_sha256 = hashlib.file_digest(artifact, "sha256").hexdigest()
    if actual_sha256 != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {path.name}")


def download(request: Request, path: Path, expected_sha256: str) -> None:
    if path.is_file():
        verify_file(path, expected_sha256)
        print(f"Verified {path.name}", flush=True)
        return
    print(f"Downloading {path.name}", flush=True)
    descriptor, name = tempfile.mkstemp(dir=CACHE, prefix=f".{path.name}.")
    staging = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as output, urlopen(request, timeout=90) as response:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        verify_file(staging, expected_sha256)
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)
    print(f"Verified {path.name}", flush=True)


def model_request(repository: str, digest: str) -> Request:
    query = urlencode({"service": "registry.docker.io", "scope": f"repository:{repository}:pull"})
    with urlopen(f"https://auth.docker.io/token?{query}", timeout=30) as response:
        token = json.load(response)["token"]
    request = Request(f"https://registry-1.docker.io/v2/{repository}/blobs/sha256:{digest}")
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    return request


def install(embeddings: bool = False) -> None:
    CACHE.mkdir(exist_ok=True)
    with (CACHE / "install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not SERVER.is_file():
            archive = CACHE / RUNTIME_ARCHIVE
            url = f"https://github.com/ggml-org/llama.cpp/releases/download/b12359/{RUNTIME_ARCHIVE}"
            download(Request(url), archive, RUNTIME_SHA256)
            with tempfile.TemporaryDirectory(dir=CACHE, prefix=".runtime-") as staging:
                with tarfile.open(archive, "r:gz") as bundle:
                    bundle.extractall(staging, filter="data")
                extracted = Path(staging) / RUNTIME
                if not (extracted / "llama-server").is_file():
                    raise ValueError("llama-server is missing from the CPU runtime archive")
                extracted.rename(CACHE / RUNTIME)
        repository = "ai/nomic-embed-text-v1.5" if embeddings else "ai/qwen3"
        model, digest = (EMBEDDING_MODEL, EMBEDDING_SHA256) if embeddings else (MODEL, MODEL_SHA256)
        if model.is_file():
            verify_file(model, digest)
            print(f"Verified {model.name}", flush=True)
        else:
            download(model_request(repository, digest), model, digest)
        if embeddings:
            license_path = CACHE / "nomic-embed-text-v1.5.LICENSE"
            if license_path.is_file():
                verify_file(license_path, EMBEDDING_LICENSE_SHA256)
            else:
                download(model_request(repository, EMBEDDING_LICENSE_SHA256), license_path, EMBEDDING_LICENSE_SHA256)
    print(f"Installed {model.name} in {CACHE}")


def serve(port: int, embeddings: bool = False, slots: int = 1) -> None:
    model, alias = (EMBEDDING_MODEL, EMBEDDING_ALIAS) if embeddings else (MODEL, MODEL_ALIAS)
    if not SERVER.is_file() or not model.is_file():
        raise ValueError("Install the selected model using scripts/local_model.py first")
    options = (
        ["--embedding", "--pooling", "mean", "--ctx-size", "4096", "--batch-size", "4096", "--ubatch-size", "4096"]
        if embeddings else ["--ctx-size", str(8192 * slots), "--reasoning", "off"]
    )
    os.execv(
        SERVER,
        [
            str(SERVER),
            "--model", str(model),
            "--alias", alias,
            "--host", "127.0.0.1",
            "--port", str(port),
            "--n-gpu-layers", "0",
            "--threads", "2" if embeddings else "4",
            "--poll", "0",
            "--parallel", str(slots),
            *options,
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("install", help="Download and verify the CPU runtime and weights")
    commands.add_parser("install-embedding", help="Download and verify the local embedding model")
    serve_command = commands.add_parser("serve", help="Run the model on the local loopback interface")
    serve_command.add_argument("--port", type=int, default=8081)
    serve_command.add_argument("--slots", type=int, default=1, help="Concurrent inference slots")
    embedding_command = commands.add_parser("serve-embedding", help="Run the local embedding service")
    embedding_command.add_argument("--port", type=int, default=8082)
    args = parser.parse_args()
    try:
        if args.command.startswith("install"):
            install(embeddings=args.command == "install-embedding")
        else:
            slots = getattr(args, "slots", 1)
            if slots < 1:
                parser.error("--slots must be greater than zero")
            serve(args.port, embeddings=args.command == "serve-embedding", slots=slots)
    except HTTPError as error:
        sys.exit(f"Download failed with HTTP {error.code} at {urlsplit(error.url).hostname}")
    except (OSError, ValueError, tarfile.TarError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
