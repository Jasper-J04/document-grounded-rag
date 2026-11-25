"""Install the local models and run the complete document QA service."""

import argparse
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

if __package__:
    from ._lock import file_lock
    from .local_model import CACHE, install, runtime_files, server_command
else:
    from _lock import file_lock
    from local_model import CACHE, install, runtime_files, server_command


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"


def check_port(port: int) -> None:
    with socket.socket() as server:
        if os.name == "nt":
            server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind((HOST, port))
        except OSError as error:
            raise RuntimeError(f"Port {port} is unavailable. Choose a different port.") from error


def check_process(process: subprocess.Popen, log: Path) -> None:
    code = process.poll()
    if code is not None:
        if os.name == "nt" and code & 0xFFFFFFFF == 0xC0000135:
            raise RuntimeError(f"{log.stem} could not load a DLL. Install the Microsoft Visual C++ Redistributable listed in README.md.")
        raise RuntimeError(f"{log.stem} exited with code {code}. See {log}.")


def wait_ready(process: subprocess.Popen, log: Path, port: int) -> None:
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        check_process(process, log)
        try:
            with opener.open(f"http://{HOST}:{port}/health", timeout=1) as response:
                if response.status == 200:
                    check_process(process, log)
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(0.3)
    raise RuntimeError(f"Port {port} did not become ready. See {log}.")


def run(model_port: int, embedding_port: int, web_port: int) -> None:
    runtime_files()
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE fts_check USING fts5(content)")
    except sqlite3.OperationalError as error:
        raise RuntimeError("SQLite FTS5 is required. Try uv's managed Python 3.12 with --managed-python.") from error
    finally:
        db.close()

    CACHE.mkdir(exist_ok=True)
    with file_lock(CACHE / "start.lock", wait=False):
        for port in (model_port, embedding_port, web_port):
            check_port(port)
        install()
        install(embeddings=True)
        env = {
            **os.environ,
            "RAG_LOCAL_BASE_URL": f"http://{HOST}:{model_port}/v1",
            "RAG_EMBED_BASE_URL": f"http://{HOST}:{embedding_port}/v1",
        }
        children = []

        def start(command, name: str, port: int):
            check_port(port)
            log = CACHE / f"start-{name}.log"
            with log.open("wb") as output:
                process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
            children.append((process, log))
            wait_ready(process, log, port)
            print(f"{name} ready on port {port}", flush=True)

        try:
            start(server_command(model_port), "chat", model_port)
            start(server_command(embedding_port, embeddings=True), "embedding", embedding_port)
            print("Preparing the retrieval index. A new dense index can take several minutes.", flush=True)
            subprocess.run([sys.executable, "-m", "rag", "index", "--dense"], cwd=ROOT, env=env, check=True)
            start([sys.executable, "-m", "rag", "serve", "--port", str(web_port)], "web", web_port)
            print(f"Open http://{HOST}:{web_port} in your browser. Press Ctrl+C to stop.", flush=True)
            while True:
                for process, log in children:
                    check_process(process, log)
                time.sleep(0.5)
        finally:
            for process, _ in reversed(children):
                if process.poll() is None:
                    process.terminate()
            for process, _ in reversed(children):
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000, help="Web port")
    parser.add_argument("--model-port", type=int, default=8081, help="Local chat model port")
    parser.add_argument("--embedding-port", type=int, default=8082, help="Local embedding port")
    args = parser.parse_args()
    ports = (args.model_port, args.embedding_port, args.port)
    if len(set(ports)) != 3 or any(not 1 <= port <= 65535 for port in ports):
        parser.error("Use three different ports between 1 and 65535.")

    def interrupt(_signal, _frame):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, interrupt)
    signal.signal(signal.SIGTERM, interrupt)
    try:
        run(*ports)
    except KeyboardInterrupt:
        print("Local services stopped.", flush=True)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Startup failed: {error}\n")


if __name__ == "__main__":
    main()
