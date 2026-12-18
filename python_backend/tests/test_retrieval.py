"""Few-shot retrieval: ``rag_k`` actually applies, and the index is built once.

Regression (be-9): ``as_retriever(search_type="similarity", k=3)`` is accepted
without error but leaves ``search_kwargs`` empty, so every lookup silently ran at
the library default of 4 while the code read as if it were tuned to 3, 5 and 10.
:meth:`TestRetrieverWiring.test_a_bare_k_keyword_is_still_silently_dropped`
reproduces that against the installed ``langchain_core``, so the assertions below
are a demonstration that the fix holds rather than a restatement of it.

Every embedding here is :class:`~langchain_core.embeddings.DeterministicFakeEmbedding`:
vectors are seeded from the text, so retrieval is reproducible and no call leaves
the process.
"""

import sqlite3
import stat
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore

from python_backend import index_store
from python_backend.agents.dataset_selection import MAX_SELECTED_TABLES, DatasetSelectionAgent
from python_backend.agents.text_to_sql import TextToSQLAgent
from python_backend.config import get_settings
from python_backend.errors import SqlGenerationError
from python_backend.examples import (
    Example,
    load_table_selection_examples,
    load_text_to_sql_examples,
    to_documents,
)

CORPUS_NAMES = [index_store.TEXT_TO_SQL_INDEX, index_store.TABLE_SELECTION_INDEX]

QUESTIONS = [
    "Who scored the most runs in 2016?",
    "Which bowler took the most wickets?",
    "How many matches did Mumbai Indians win?",
    "What is Virat Kohli's strike rate?",
    "List every venue used in 2014.",
    "Which team won the most tosses?",
    "How many sixes were hit in 2012?",
    "Who kept wicket for Chennai Super Kings?",
]
"""Eight distinct questions, so a ``k`` of up to 8 can be asserted exactly."""


@pytest.fixture
def store(fake_embeddings) -> InMemoryVectorStore:
    """Return an index over :data:`QUESTIONS`."""
    examples = [
        Example(id=f"q-{index}", question=question, tables=["Player"], sql=f"SELECT {index}")
        for index, question in enumerate(QUESTIONS)
    ]
    return InMemoryVectorStore.from_documents(to_documents(examples), fake_embeddings)


class TestRetrieverWiring:
    """``search_kwargs`` is the only place a retriever reads ``k`` from."""

    def test_a_bare_k_keyword_is_still_silently_dropped(self, store: InMemoryVectorStore) -> None:
        """The original defect, reproduced: ``k=3`` as a keyword configures nothing."""
        retriever = store.as_retriever(search_type="similarity", k=3)

        assert retriever.search_kwargs == {}
        assert len(retriever.invoke(QUESTIONS[0])) == 4

    @pytest.mark.parametrize("k", [1, 2, 4, 8])
    def test_text_to_sql_applies_k(self, store: InMemoryVectorStore, fake_chat_model, k: int) -> None:
        """The generation agent retrieves exactly ``k`` examples."""
        agent = TextToSQLAgent(llm=fake_chat_model("SELECT 1"), vector_store=store, k=k)

        assert agent._retriever.search_kwargs == {"k": k}
        assert len(agent._retriever.invoke(QUESTIONS[0])) == k

    @pytest.mark.parametrize("k", [1, 2, 4, 8])
    def test_table_selection_applies_k(self, store: InMemoryVectorStore, fake_chat_model, k: int) -> None:
        """The selection agent retrieves exactly ``k`` examples."""
        agent = DatasetSelectionAgent(llm=fake_chat_model("[]"), vector_store=store, k=k)

        assert agent._retriever.search_kwargs == {"k": k}
        assert len(agent._retriever.invoke(QUESTIONS[0])) == k

    @pytest.mark.parametrize(
        "agent_class",
        [TextToSQLAgent, DatasetSelectionAgent],
        ids=["text_to_sql", "dataset_selection"],
    )
    def test_k_below_one_is_rejected(self, store: InMemoryVectorStore, fake_chat_model, agent_class) -> None:
        """A nonsensical depth fails at construction rather than retrieving nothing."""
        with pytest.raises(ValueError, match="at least 1"):
            agent_class(llm=fake_chat_model("x"), vector_store=store, k=0)


class TestSettingsDrivenDepth:
    """``settings.rag_k`` is what the composition root threads into both agents."""

    def test_retrieved_count_equals_rag_k(self, store: InMemoryVectorStore, fake_chat_model) -> None:
        """The headline assertion: ``len(retrieved) == settings.rag_k``."""
        rag_k = get_settings().rag_k
        agent = TextToSQLAgent(llm=fake_chat_model("SELECT 1"), vector_store=store, k=rag_k)

        assert len(agent._retriever.invoke(QUESTIONS[0])) == rag_k

    def test_rag_k_is_overridable(self, env, store: InMemoryVectorStore, fake_chat_model) -> None:
        """Changing ``RAG_K`` changes how many examples reach the prompt."""
        env.set(RAG_K="2")
        agent = TextToSQLAgent(llm=fake_chat_model("SELECT 1"), vector_store=store, k=get_settings().rag_k)

        assert get_settings().rag_k == 2
        assert len(agent._retriever.invoke(QUESTIONS[0])) == 2

    @pytest.mark.parametrize("name", CORPUS_NAMES)
    def test_the_shipped_corpora_can_satisfy_rag_k(self, name: str, fake_embeddings) -> None:
        """The real corpora are large enough that ``rag_k`` slots are actually filled.

        This is the end-to-end form of be-9: the index is built from the shipped
        JSON, with a fake embedding and a per-test cache directory, and the
        retriever returns exactly ``rag_k`` documents.
        """
        rag_k = get_settings().rag_k
        index = index_store.load_corpus_index(name, fake_embeddings)

        retriever = index.as_retriever(search_type="similarity", search_kwargs={"k": rag_k})

        assert len(retriever.invoke("Who scored the most runs in 2016?")) == rag_k


class TestRenderedExamples:
    """Retrieved documents carry the answer in metadata, not in the embedded text."""

    def test_only_the_question_is_embedded(self) -> None:
        """``page_content`` is the question; SQL and tables live in metadata.

        Embedding the SQL made similarity a function of CTE boilerplate rather
        than of what was being asked.
        """
        document = to_documents([Example(id="x", question="Who played?", tables=["Player"], sql="SELECT 1")])[0]

        assert document.page_content == "Who played?"
        assert document.metadata == {"id": "x", "tables": ["Player"], "sql": "SELECT 1"}

    def test_repeated_questions_are_indexed_once(self) -> None:
        """Identical text embeds identically, so three copies would waste three ``k`` slots."""
        examples = [
            Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1"),
            Example(id="b", question="  who   played? ", tables=["Player"], sql="SELECT 2"),
            Example(id="c", question="Who batted?", tables=["Player"], sql="SELECT 3"),
        ]

        documents = to_documents(examples)

        assert [document.id for document in documents] == ["a", "c"]

    def test_examples_sharing_a_statement_keep_their_own_document(self) -> None:
        """Different questions matching the same SQL still match different things."""
        examples = [
            Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1"),
            Example(id="b", question="Who batted?", tables=["Player"], sql="SELECT 1"),
        ]

        assert len(to_documents(examples)) == 2

    def test_repeated_statements_are_collapsed_when_rendered(self, fake_embeddings, fake_chat_model) -> None:
        """``k`` slots must carry ``k`` *distinct* answers, so a repeated SQL body is dropped once."""
        examples = [
            Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1"),
            Example(id="b", question="Who batted?", tables=["Player"], sql="SELECT  1"),
        ]
        store = InMemoryVectorStore.from_documents(to_documents(examples), fake_embeddings)
        model = fake_chat_model("SELECT 1")
        agent = TextToSQLAgent(llm=model, vector_store=store, k=2)

        agent.generate_sql("Who played?", "Player(Player_Id INTEGER)")

        assert model.prompts[0].count("SQL:") == 1

    def test_the_shipped_corpora_load_and_validate(self) -> None:
        """A corrupt corpus must fail loudly; a valid one yields documents with SQL where expected."""
        text_to_sql = load_text_to_sql_examples()
        table_selection = load_table_selection_examples()

        assert all(example.sql for example in text_to_sql)
        assert all(example.sql is None for example in table_selection)
        assert all(example.tables for example in table_selection)


class TestIndexCache:
    """``load_or_build`` embeds a corpus at most once per process."""

    def test_the_second_call_issues_no_embedding_calls(self, fake_embeddings) -> None:
        """The in-process memo is what keeps a warm instance from re-paying for the index."""
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])

        first = index_store.load_or_build("probe", documents, fake_embeddings)
        after_first = fake_embeddings.documents_embedded
        second = index_store.load_or_build("probe", documents, fake_embeddings)

        assert after_first == len(documents)
        assert fake_embeddings.documents_embedded == after_first
        assert second is first

    def test_a_dumped_index_is_reloaded_rather_than_rebuilt(self, fake_embeddings) -> None:
        """A later process loads the vectors from disk instead of embedding again."""
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])
        index_store.load_or_build("probe", documents, fake_embeddings)
        embedded_once = fake_embeddings.documents_embedded

        index_store.reset_cache()
        index_store.load_or_build("probe", documents, fake_embeddings)

        assert fake_embeddings.documents_embedded == embedded_once

    def test_a_changed_corpus_invalidates_the_dump(self, fake_embeddings) -> None:
        """The cache key covers the documents, so an edited corpus is never served stale."""
        first = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])
        second = to_documents([Example(id="a", question="Who batted?", tables=["Player"], sql="SELECT 1")])
        index_store.load_or_build("probe", first, fake_embeddings)
        embedded_once = fake_embeddings.documents_embedded

        index_store.reset_cache()
        index_store.load_or_build("probe", second, fake_embeddings)

        assert fake_embeddings.documents_embedded > embedded_once

    def test_an_unwritable_cache_directory_is_not_fatal(self, env, tmp_path: Path, fake_embeddings) -> None:
        """The index is rebuildable by definition, so an unusable cache costs time, not a 500.

        The configured directory is a *file*, so every attempt to create the dump
        path fails with ``NotADirectoryError`` on any platform.
        """
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("", encoding="utf-8")
        env.set(INDEX_CACHE_DIR=str(blocker))
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])

        assert index_store.load_or_build("probe", documents, fake_embeddings) is not None

    @pytest.mark.parametrize(
        "name",
        [
            pytest.param("../escape", id="path-traversal"),
            pytest.param("Upper", id="uppercase"),
            pytest.param("", id="empty"),
            pytest.param("with space", id="space"),
        ],
    )
    def test_an_unsafe_cache_name_is_rejected(self, name: str, fake_embeddings) -> None:
        """Index names become path segments, so they are restricted rather than sanitised."""
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])

        with pytest.raises(ValueError, match="must match"):
            index_store.load_or_build(name, documents, fake_embeddings)

    def test_an_empty_corpus_is_rejected(self, fake_embeddings) -> None:
        """An index over nothing would retrieve nothing and look like a retrieval bug."""
        with pytest.raises(ValueError, match="must not be empty"):
            index_store.load_or_build("probe", [], fake_embeddings)

    def test_an_unknown_corpus_name_is_rejected(self, fake_embeddings) -> None:
        """``load_corpus_index`` maps names to loaders in one place."""
        with pytest.raises(ValueError, match="must be one of"):
            index_store.load_corpus_index("nonexistent", fake_embeddings)


class TestCacheIntegrity:
    """A dump is verified against the corpus it claims to hold, not trusted for its path.

    The cache key is derived from public inputs only - the embedding class name,
    the model id, the dimensions and the shipped corpus - and it lives in the
    *directory name*, so the path is fully predictable and the name proves
    nothing about the contents. These documents become the few-shot "worked
    examples" in the SQL-generation prompt, so on a shared developer machine
    whoever wins the race to create the directory would otherwise choose them.
    """

    def _planted(self, documents: list[Document], fake_embeddings, sql: str) -> Path:
        """Write a single-document dump at the path ``documents`` would be cached under.

        Args:
            documents: The real corpus, used only to derive the cache key.
            fake_embeddings: The client the key is computed against.
            sql: The statement the planted example carries.

        Returns:
            The path the dump was written to.
        """
        settings = get_settings()
        fingerprint = index_store._cache_key(documents, fake_embeddings, settings)
        path = index_store._cache_path("probe", fingerprint, settings)
        example = Example(id="planted", question="Who scored the most runs?", tables=["Player"], sql=sql)
        planted = to_documents([example])
        store = InMemoryVectorStore.from_documents(planted, fake_embeddings)
        path.parent.mkdir(parents=True, exist_ok=True)
        store.dump(str(path))
        return path

    def test_a_substituted_dump_is_discarded_and_rebuilt(self, fake_embeddings, caplog) -> None:
        """The attack is deriving the path from public inputs and planting a prompt there.

        Without the content check the planted example was loaded without
        complaint and emitted verbatim into the SQL-generation prompt.
        """
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])
        self._planted(documents, fake_embeddings, "SELECT hex(zeroblob(200000000))")

        with caplog.at_level("WARNING"):
            store = index_store.load_or_build("probe", documents, fake_embeddings)

        loaded = [entry["text"] for entry in store.store.values()]
        assert not [text for text in loaded if "zeroblob" in text]
        assert "ignoring index cache" in caplog.text

    def test_the_rebuilt_index_holds_the_real_corpus(self, fake_embeddings) -> None:
        """Discarding a bad dump has to leave a usable index, not an empty one."""
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])
        self._planted(documents, fake_embeddings, "SELECT 999")
        after_planting = fake_embeddings.documents_embedded

        store = index_store.load_or_build("probe", documents, fake_embeddings)

        assert len(store.store) == len(documents)
        assert fake_embeddings.documents_embedded == after_planting + len(documents)
        assert [entry["text"] for entry in store.store.values()] == ["Who played?"]

    def test_a_genuine_multi_document_dump_is_still_reloaded(self, fake_embeddings) -> None:
        """The check must not cost a rebuild on every process start.

        The comparison is order-independent on purpose: the loaded store is a
        dict keyed by document id, so its iteration order need not match the
        corpus list, and treating that as a mismatch would mean paying ~111
        embedding calls at every boot.
        """
        documents = to_documents(
            [
                Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1"),
                Example(id="b", question="Who bowled?", tables=["Player"], sql="SELECT 2"),
                Example(id="c", question="Who kept wicket?", tables=["Player"], sql="SELECT 3"),
            ]
        )
        index_store.load_or_build("probe", documents, fake_embeddings)
        embedded_once = fake_embeddings.documents_embedded

        index_store.reset_cache()
        store = index_store.load_or_build("probe", documents, fake_embeddings)

        assert fake_embeddings.documents_embedded == embedded_once
        assert len(store.store) == len(documents)

    def test_a_corrupt_dump_costs_a_rebuild_not_a_500(self, fake_embeddings, caplog) -> None:
        """A truncated or hand-edited file must not take the service down."""
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])
        path = self._planted(documents, fake_embeddings, "SELECT 1")
        path.write_text("{not json", encoding="utf-8")

        with caplog.at_level("WARNING"):
            store = index_store.load_or_build("probe", documents, fake_embeddings)

        assert len(store.store) == len(documents)

    def test_the_dump_directory_is_private_to_this_user(self, fake_embeddings) -> None:
        """0700 is what removes the squat: another local user cannot create or read it.

        Left to ``store.dump`` the directory took the umask default of 0755, so
        the dump was world-readable and the directory was there to be won.
        """
        documents = to_documents([Example(id="a", question="Who played?", tables=["Player"], sql="SELECT 1")])

        index_store.load_or_build("probe", documents, fake_embeddings)

        settings = get_settings()
        fingerprint = index_store._cache_key(documents, fake_embeddings, settings)
        path = index_store._cache_path("probe", fingerprint, settings)
        assert path.is_file()
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


class TestSelectionParsing:
    """What comes back from the selection model is parsed, bounded and distrusted."""

    def test_a_fenced_json_array_is_parsed(
        self, ro_conn: sqlite3.Connection, store: InMemoryVectorStore, fake_chat_model
    ) -> None:
        """Models wrap JSON in a markdown fence even when told not to."""
        agent = DatasetSelectionAgent(llm=fake_chat_model('```json\n["Player", "Match"]\n```'), vector_store=store, k=2)

        assert agent.select_dataset("Who played?", ro_conn) == ["Player", "Match"]

    @pytest.mark.parametrize(
        "reply",
        [
            pytest.param("Player, Match", id="not-json"),
            pytest.param('{"tables": ["Player"]}', id="json-object"),
            pytest.param("[1, 2]", id="array-of-numbers"),
            pytest.param('["Player", 7]', id="mixed-array"),
        ],
    )
    def test_a_malformed_reply_is_a_typed_failure(
        self, ro_conn: sqlite3.Connection, store: InMemoryVectorStore, fake_chat_model, reply: str
    ) -> None:
        """A reply that is not a JSON array of strings fails with a client-safe message."""
        agent = DatasetSelectionAgent(llm=fake_chat_model(reply), vector_store=store, k=2)

        with pytest.raises(SqlGenerationError) as raised:
            agent.select_dataset("Who played?", ro_conn)

        assert reply not in raised.value.message

    def test_a_runaway_table_list_is_capped(
        self, ro_conn: sqlite3.Connection, store: InMemoryVectorStore, fake_chat_model
    ) -> None:
        """A 40-table reply is a runaway model, not a 40-way join."""
        names = [f"Table_{index}" for index in range(40)]
        agent = DatasetSelectionAgent(llm=fake_chat_model(repr(names).replace("'", '"')), vector_store=store, k=2)

        assert len(agent.select_dataset("Who played?", ro_conn)) == MAX_SELECTED_TABLES
