"""Build-once, reuse-forever storage for the few-shot retrieval indexes.

The old pipeline built four in-memory Chroma collections at import (about 132
embedding calls before the first request) and two more inside every ``/query``,
``/h2h`` and ``/what-if`` handler. This module replaces all of that with
:class:`~langchain_core.vectorstores.InMemoryVectorStore`, persisted with its
``dump``/``load`` JSON helpers:

* **Once per process.** :func:`load_or_build` memoises by cache key, so a second
  call for the same corpus issues zero embedding calls.
* **Once per deployment, in practice.** The dump is written under
  ``settings.index_cache_dir``; a later process loads the vectors instead of
  paying for them again. The directory is a cache, so losing it is a cost, never
  a correctness problem.
* **Keyed, so it cannot go stale.** The cache key is the embedding client class,
  the embedding model id, the output dimensionality and a fingerprint of the
  documents themselves. Change the client, the model, the dimensions or the
  corpus and the old dump is ignored rather than silently served.
* **Checked, so it cannot be substituted.** The key lives in the *directory
  name* and is derived from public inputs alone, so the path is predictable and
  the name proves nothing about the contents. A loaded dump is therefore
  verified against the corpus it claims to hold before it is used: these
  documents become the few-shot "worked examples" in the SQL-generation prompt,
  and on a shared developer machine anyone who wins the race to create the
  directory would otherwise choose them. The dump is also written 0700.

111 documents brute-force-scanned is microseconds, which is why Chroma - stale
since 2026-05 and carrying onnxruntime and sqlalchemy native wheels - is gone.
"""

import hashlib
import json
import logging
import re
import threading
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from python_backend.config import Settings, get_settings
from python_backend.examples import load_table_selection_examples, load_text_to_sql_examples, to_documents

__all__ = [
    "TABLE_SELECTION_INDEX",
    "TEXT_TO_SQL_INDEX",
    "build_index_cache",
    "load_corpus_index",
    "load_or_build",
    "reset_cache",
]

logger = logging.getLogger(__name__)

TEXT_TO_SQL_INDEX = "text_to_sql"
"""Cache name of the index over the text-to-SQL corpus."""

TABLE_SELECTION_INDEX = "table_selection"
"""Cache name of the index over the table-selection corpus."""

_NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
"""Index names become path segments, so they are restricted rather than sanitised."""

_FINGERPRINT_CHARS = 16
"""Characters of the cache-key digest kept in the directory name."""

_cache: dict[tuple[str, str], InMemoryVectorStore] = {}
_cache_lock = threading.Lock()


def _cache_key(documents: list[Document], embedding: Embeddings, settings: Settings) -> str:
    """Return the fingerprint that identifies this corpus under this embedding client.

    Args:
        documents: The documents that would be embedded.
        embedding: The client that would embed them. Its *class* is part of the
            key, so a dump written by a test fake can never be loaded as if it
            held real vectors - the two share ``/tmp`` on a developer machine,
            and nothing in the dump itself records which produced it.
        settings: Resolved settings supplying the model id and dimensions.

    Returns:
        A short hex digest over the embedding client class, the embedding model
        id, the output dimensionality and every document's id, text and
        metadata.
    """
    digest = hashlib.sha256()
    digest.update(type(embedding).__name__.encode("utf-8"))
    digest.update(settings.gemini_embedding_model.encode("utf-8"))
    digest.update(str(settings.embedding_dimensions).encode("utf-8"))
    for document in documents:
        digest.update(b"\x00")
        digest.update((document.id or "").encode("utf-8"))
        digest.update(document.page_content.encode("utf-8"))
        digest.update(json.dumps(document.metadata, sort_keys=True, default=str).encode("utf-8"))
    return digest.hexdigest()[:_FINGERPRINT_CHARS]


def _cache_path(name: str, fingerprint: str, settings: Settings) -> Path:
    """Return the dump path for ``name`` under the given cache key."""
    return settings.index_cache_dir / fingerprint / f"{name}.json"


def load_or_build(
    name: str,
    docs: list[Document],
    emb: Embeddings,
    *,
    settings: Settings | None = None,
) -> InMemoryVectorStore:
    """Return the vector index for ``docs``, embedding them at most once.

    Resolution order: the in-process cache, then the dump on disk, then a fresh
    build that is dumped for the next process. A dump that cannot be read or
    written is logged and skipped - the index is rebuildable by definition.

    Args:
        name: Cache name, for example :data:`TEXT_TO_SQL_INDEX`. Lower-case
            letters, digits, ``-`` and ``_`` only, because it becomes a filename.
        docs: Documents to index, from
            :func:`~python_backend.examples.to_documents`.
        emb: Embedding client, from :func:`~python_backend.llm.embeddings`. Tests
            pass a fake.
        settings: Injected settings, for tests. Defaults to :func:`get_settings`.

    Returns:
        A populated :class:`~langchain_core.vectorstores.InMemoryVectorStore`.

    Raises:
        ValueError: If ``name`` is not a safe cache name or ``docs`` is empty.
    """
    if not _NAME_PATTERN.fullmatch(name):
        raise ValueError(f"'name' must match {_NAME_PATTERN.pattern!r}, got {name!r}")
    if not docs:
        raise ValueError(f"'docs' must not be empty when building index {name!r}")

    resolved = settings or get_settings()
    fingerprint = _cache_key(docs, emb, resolved)
    key = (name, fingerprint)

    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            logger.debug("index %s served from the in-process cache", name)
            return cached

        path = _cache_path(name, fingerprint, resolved)
        store = _load_dump(path, emb, docs)
        if store is None:
            logger.info("building index %s over %d document(s)", name, len(docs))
            store = InMemoryVectorStore.from_documents(docs, emb)
            _write_dump(store, path)
        _cache[key] = store
        return store


def reset_cache() -> None:
    """Forget every memoised index, so the next call rebuilds or reloads.

    Only the in-process memo is dropped; dumps on disk are left alone. Tests
    need this because :func:`load_or_build` is deliberately process-wide: a test
    that asserts the *build* path would otherwise be served by whatever an
    earlier test in the same session put in the memo, making the suite
    order-dependent.
    """
    with _cache_lock:
        _cache.clear()
    logger.debug("in-process index cache cleared")


def _document_identity(document: Document) -> tuple[str, str, str]:
    """Return the comparable identity of one document: id, text and metadata."""
    return (
        document.id or "",
        document.page_content,
        json.dumps(document.metadata, sort_keys=True, default=str),
    )


def _holds_corpus(store: InMemoryVectorStore, docs: list[Document]) -> bool:
    """Return whether a loaded store really holds ``docs``.

    The cache key is in the path, not in the dump, so the filename asserts
    nothing about the contents. This compares the loaded documents against the
    corpus the caller asked for, which is the claim the path is making.
    Order-independent on purpose: a dump that round-trips the same documents in
    a different order is still the right corpus, and treating that as a mismatch
    would cost a full rebuild - ~111 embedding calls - on every process start.

    Args:
        store: The store just loaded from disk.
        docs: The corpus the cache key was computed over.

    Returns:
        ``True`` when the contents match document for document.
    """
    loaded = sorted(
        _document_identity(Document(id=entry.get("id"), page_content=entry["text"], metadata=entry["metadata"]))
        for entry in store.store.values()
    )
    return loaded == sorted(_document_identity(document) for document in docs)


def _load_dump(path: Path, emb: Embeddings, docs: list[Document]) -> InMemoryVectorStore | None:
    """Load a dumped index, or return ``None`` when there is nothing usable.

    Args:
        path: Dump location, derived from the cache key.
        emb: Embedding client the loaded vectors are attributed to.
        docs: The corpus the dump is required to hold. A dump that holds
            anything else is discarded rather than served, because these
            documents end up in the SQL-generation prompt.
    """
    if not path.is_file():
        logger.debug("no cached index at %s", path)
        return None
    try:
        store = InMemoryVectorStore.load(str(path), emb)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        # A truncated or hand-edited dump must cost a rebuild, not a 500.
        logger.warning("ignoring unreadable index cache %s: %s", path, error)
        return None
    try:
        matches = _holds_corpus(store, docs)
    except (AttributeError, KeyError, TypeError) as error:
        logger.warning("ignoring index cache %s with an unexpected layout: %s", path, error)
        return None
    if not matches:
        logger.warning(
            "ignoring index cache %s: it holds %d document(s) that are not the %d-document corpus it is keyed for",
            path,
            len(store.store),
            len(docs),
        )
        return None
    logger.info("loaded index cache %s with %d vector(s)", path, len(store.store))
    return store


def _write_dump(store: InMemoryVectorStore, path: Path) -> None:
    """Persist an index, tolerating a read-only or full cache directory."""
    try:
        # Created here rather than left to store.dump, which would use the
        # umask default (0755) and leave the dump world-readable and the
        # directory squattable by another local user.
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        store.dump(str(path))
    except OSError as error:
        logger.warning("could not write index cache %s: %s", path, error)
        return
    logger.info("wrote index cache %s", path)


def load_corpus_index(name: str, emb: Embeddings, *, settings: Settings | None = None) -> InMemoryVectorStore:
    """Return the index for one of the two shipped corpora.

    This is the entry point the application uses, so the corpus-to-index mapping
    lives in one place instead of being repeated in the composition root and in
    the cache-warming step.

    Args:
        name: :data:`TEXT_TO_SQL_INDEX` or :data:`TABLE_SELECTION_INDEX`.
        emb: Embedding client.
        settings: Injected settings, for tests.

    Returns:
        The populated index for that corpus.

    Raises:
        ValueError: If ``name`` is not a known corpus.
        ConfigError: If the corpus file is missing or invalid.
    """
    loaders = {
        TEXT_TO_SQL_INDEX: load_text_to_sql_examples,
        TABLE_SELECTION_INDEX: load_table_selection_examples,
    }
    if name not in loaders:
        raise ValueError(f"'name' must be one of {sorted(loaders)}, got {name!r}")
    return load_or_build(name, to_documents(loaders[name]()), emb, settings=settings)


def build_index_cache() -> None:
    """Embed both corpora and write their dumps, then exit.

    Run as ``python -m python_backend.index_store`` from the repository root.
    This is an operator convenience for warming a cache directory that survives,
    not a build step: the image does not invoke it, because doing so would need
    a real API key as a build argument. In the deployed container the cache
    therefore starts empty and is built by the first analysis request, which is
    what the lazy agent graph is designed for.

    Raises:
        ConfigError: If a corpus file is missing or invalid.
        pydantic.ValidationError: If ``GOOGLE_API_KEY`` is unset.
    """
    # Imported here so that `import python_backend.index_store` needs no API key:
    # only this entry point constructs a real embedding client.
    from python_backend.llm import embeddings

    settings = get_settings()
    client = embeddings(settings=settings)
    for name in (TEXT_TO_SQL_INDEX, TABLE_SELECTION_INDEX):
        store = load_corpus_index(name, client, settings=settings)
        logger.info("index %s ready with %d vector(s)", name, len(store.store))


if __name__ == "__main__":  # pragma: no cover - operational entry point
    from python_backend.logging_config import configure_logging

    configure_logging(get_settings().log_level)
    build_index_cache()
