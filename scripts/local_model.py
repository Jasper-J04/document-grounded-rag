"""Install the pinned CPU runtime and serve the local Qwen3 checkpoint."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

if __package__:
    from ._lock import file_lock
else:
    from _lock import file_lock


CACHE = Path(__file__).resolve().parents[1] / ".local-model"
RUNTIME = "llama-b12359"
RUNTIMES = {
    ("Linux", "x86_64"): ("ubuntu-x64.tar.gz", "0bc1f091e8916102b6d8f2cf944233a620e90a0f856c72d0ce41150c65c2e72e"),
    ("Linux", "arm64"): ("ubuntu-arm64.tar.gz", "dc7aa17a67884619b7223870aca9fd6addbc01717713b04a714add1c31137359"),
    ("Darwin", "arm64"): ("macos-arm64.tar.gz", "82b00abc740160e1b9980e6cc79c117345fa34af058c80e6c0a69aa8ddccde75"),
    ("Windows", "x86_64"): ("win-cpu-x64.zip", "837c1655e87df3b66989f4be33a792a1399c785bf259038dc75c900096683e69"),
    ("Windows", "arm64"): ("win-cpu-arm64.zip", "d27564c754478d2832789dfcebfc5ace018e36a224c41d810b7cbc1ba8243ec0"),
}

MODEL = CACHE / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
MODEL_SHA256 = "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"
MODEL_ALIAS = "qwen3-4b-instruct-2507-q4-k-m"
EMBEDDING_MODEL = CACHE / "nomic-embed-text-v1.5.f16.gguf"
EMBEDDING_SHA256 = "f7af6f66802f4df86eda10fe9bbcfc75c39562bed48ef6ace719a251cf1c2fdb"
EMBEDDING_LICENSE_SHA256 = "609e2cb599f84aaa41d8ef29d8fdb04d164fab22e8d9292ca34a599d0f56a338"
EMBEDDING_ALIAS = "nomic-embed-text-v1.5"


def runtime_files() -> tuple[Path, str, Path]:
    system, machine = platform.system(), platform.machine().lower()
    machine = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    if (system, machine) not in RUNTIMES:
        raise ValueError(f"Unsupported model runtime on {system} {machine}. Use Linux or Windows x64/ARM64, or an Apple Silicon Mac.")
    asset, digest = RUNTIMES[system, machine]
    target = asset.removesuffix(".tar.gz").removesuffix(".zip")
    # Keep the path for existing Linux x64 installations.
    directory = RUNTIME if target == "ubuntu-x64" else f"{RUNTIME}-{target}"
    binary = "llama-server.exe" if system == "Windows" else "llama-server"
    return CACHE / f"{RUNTIME}-bin-{asset}", digest, CACHE / directory / binary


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
    archive, runtime_digest, server = runtime_files()
    CACHE.mkdir(exist_ok=True)
    with file_lock(CACHE / "install.lock"):
        if not server.is_file():
            url = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME.removeprefix('llama-')}/{archive.name}"
            download(Request(url), archive, runtime_digest)
            with tempfile.TemporaryDirectory(dir=CACHE, prefix=".runtime-") as staging:
                extracted = Path(staging) / RUNTIME
                if archive.suffix == ".zip":
                    with ZipFile(archive) as bundle:
                        bundle.extractall(extracted)
                else:
                    with tarfile.open(archive, "r:gz") as bundle:
                        bundle.extractall(staging, filter="data")
                if not (extracted / server.name).is_file():
                    raise ValueError(f"{server.name} is missing from the CPU runtime archive")
                extracted.rename(server.parent)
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


def server_command(port: int, embeddings: bool = False, slots: int = 1) -> list[str]:
    _, _, server = runtime_files()
    model, alias = (EMBEDDING_MODEL, EMBEDDING_ALIAS) if embeddings else (MODEL, MODEL_ALIAS)
    if not server.is_file() or not model.is_file():
        raise ValueError("Install the selected model using scripts/local_model.py first")
    options = (
        ["--embedding", "--pooling", "mean", "--ctx-size", "4096", "--batch-size", "4096", "--ubatch-size", "4096"]
        if embeddings else ["--ctx-size", str(8192 * slots), "--reasoning", "off"]
    )
    return [
        str(server), "--model", str(model), "--alias", alias,
        "--host", "127.0.0.1", "--port", str(port), "--n-gpu-layers", "0",
        "--threads", "2" if embeddings else "4", "--poll", "0", "--parallel", str(slots),
        *options,
    ]


def serve(port: int, embeddings: bool = False, slots: int = 1) -> None:
    command = server_command(port, embeddings, slots)
    if os.name == "nt":
        sys.exit(subprocess.call(command))
    os.execv(command[0], command)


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
    except (OSError, ValueError, tarfile.TarError, BadZipFile) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
