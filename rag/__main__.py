import argparse

from .index import CorpusIndex
from .models import Embedder, ServiceError


def main():
    parser = argparse.ArgumentParser(description="Build the document index or launch the QA application.")
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    index.add_argument("--dense", action="store_true", help="Encode the selected corpus using the local embedding service.")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", default=3000, type=int)
    options = parser.parse_args()
    if options.command == "serve":
        import uvicorn
        uvicorn.run("rag.app:app", host=options.host, port=options.port)
        return
    corpus = CorpusIndex()
    print(f"{len(corpus.chunks)} indexed passages, corpus {corpus.fingerprint}", flush=True)
    if options.dense:
        import os
        embedder = Embedder(os.getenv("RAG_EMBED_BASE_URL", "http://127.0.0.1:8082/v1"))
        try:
            print(f"Dense index: {corpus.build_vectors(embedder)}")
        except ServiceError as error:
            parser.exit(1, f"{error}\n")
        finally:
            embedder.client.close()


if __name__ == "__main__":
    main()
