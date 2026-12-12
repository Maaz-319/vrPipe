import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings
from app.rag.pipeline import ChunkIngestPipeline
from app.rag.runtime import build_store, code_operation_ids, rag_collections
from app.rag.types import CODE, PLAYBOOK


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.rag.index",
        description="Index the playbook and VAmPI code into pgvector.",
    )
    parser.add_argument("--playbook", action="store_true", help="index the playbook")
    parser.add_argument("--code", action="store_true", help="index the VAmPI code")
    parser.add_argument("--all", action="store_true", help="same as --playbook --code")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="delete the chosen collections first, then re-embed everything",
    )
    args = parser.parse_args(argv)
    if not (args.playbook or args.code or args.all):
        parser.error("choose --playbook, --code or --all")
    return args


async def run(names: list[str], *, rebuild: bool) -> None:
    """Index the named file-backed collections, printing per-collection stats."""
    operation_ids = (
        code_operation_ids(Path(settings.VAMPI_DIR)) if CODE in names else {}
    )
    collections = rag_collections(operation_ids)
    engine = create_async_engine(settings.sqlalchemy_url)
    try:
        store = build_store(engine, collections)
        await store.initialize()
        pipeline = ChunkIngestPipeline(store)
        if rebuild:
            await store.load_embedder()
        for name in names:
            if rebuild:
                print(f"{name}: cleared {await store.clear(name)}")
            stats = await pipeline.ingest(collections[name])
            print(
                f"{name}: added {stats['added']}, updated {stats['updated']}, "
                f"unchanged {stats['unchanged']}, deleted {stats['deleted']}"
            )
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    names = [
        name
        for name, chosen in ((PLAYBOOK, args.playbook), (CODE, args.code))
        if chosen or args.all
    ]
    asyncio.run(run(names, rebuild=args.rebuild))


if __name__ == "__main__":
    main()
