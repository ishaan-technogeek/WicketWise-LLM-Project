"""The provider boundary: what :mod:`python_backend.llm` actually hands the SDK.

Only client *construction* is exercised. Nothing here calls Google: the session
guard in :mod:`conftest` blocks every socket, and ``GOOGLE_API_KEY`` is the dummy
value the suite always uses. Constructing a ``ChatGoogleGenerativeAI`` issues no
request, which is what makes these assertions free.

They exist because two of this module's settings do not mean to the SDK what they
say on the field:

* ``llm_max_retries`` counts *retries*, while google-genai's
  ``HttpRetryOptions(attempts=...)`` counts total attempts including the first -
  so a default of 2 delivered one retry, not two, and the retry-budget reasoning
  in the module docstring was off by one. The conversion now happens here, at the
  one boundary that talks to the SDK, and this file is what holds it there.
* ``gemini_chat_model`` and ``gemini_embedding_model`` are research-derived
  defaults, so they have to stay overridable from the environment rather than
  being baked into a call site.
"""

import pytest

from python_backend import llm
from python_backend.config import Settings, get_settings


def _settings(**overrides: object) -> Settings:
    """Return settings for a client, built from the suite's clean environment.

    Args:
        **overrides: Fields to replace, for example ``llm_max_retries=5``.

    Returns:
        The resolved settings with ``overrides`` applied.
    """
    return get_settings().model_copy(update=overrides)


class TestRetryTranslation:
    """``max_retries`` means attempts to the SDK, so the setting is converted, not forwarded."""

    @pytest.mark.parametrize(
        ("retries", "expected_attempts"),
        [
            pytest.param(0, 1, id="no-retries-is-one-attempt"),
            pytest.param(1, 2, id="one-retry-is-two-attempts"),
            pytest.param(2, 3, id="default-two-retries-is-three-attempts"),
            pytest.param(5, 6, id="five-retries-is-six-attempts"),
        ],
    )
    def test_the_setting_is_incremented_for_the_sdk(self, env, retries: int, expected_attempts: int) -> None:
        """One retry must buy one extra call, which means attempts = retries + 1.

        Forwarding the value unchanged made ``LLM_MAX_RETRIES=1`` mean "no
        retries at all", because ``stop_after_attempt(1)`` stops after the
        initial call.
        """
        client = llm.chat_model(settings=_settings(llm_max_retries=retries))

        assert client.max_retries == expected_attempts

    def test_the_default_setting_allows_two_retries(self, env) -> None:
        """The shipped default is asserted on its own, since it is the deployed value."""
        assert get_settings().llm_max_retries == 2
        assert llm.chat_model().max_retries == 3

    def test_an_explicit_override_is_converted_too(self, env) -> None:
        """A caller passing ``0`` means "call once", not "call zero times"."""
        assert llm.chat_model(max_retries=0).max_retries == 1

    def test_the_repair_client_makes_exactly_one_attempt(self, env) -> None:
        """The application-level repair loop is the retry budget, so the transport adds none.

        Doubling them is how one HTTP request turned into ~18 model calls.
        """
        client = llm.repair_chat_model(settings=_settings(sql_repair_attempts=2))

        assert client.max_retries == 1

    def test_the_repair_client_keeps_a_budget_when_repair_is_off(self, env) -> None:
        """With no semantic retries, a transient 503 still has to be absorbed somewhere."""
        client = llm.repair_chat_model(settings=_settings(sql_repair_attempts=0, llm_max_retries=2))

        assert client.max_retries == 3


class TestClientConfiguration:
    """Timeout and model id both come from settings, never from a literal at a call site."""

    def test_every_client_carries_the_configured_timeout(self, env) -> None:
        """An unbounded call on a 0.1-CPU box is how a request outlives its caller."""
        client = llm.chat_model(settings=_settings(llm_timeout_s=12.5))

        assert client.timeout == 12.5

    def test_the_chat_model_id_is_overridable(self, env) -> None:
        """The default is research-derived, so it must not be hardcoded at the call site."""
        env.set(GEMINI_CHAT_MODEL="gemini-test-model")

        assert llm.chat_model().model.endswith("gemini-test-model")

    def test_the_embedding_model_id_and_dimensions_are_overridable(self, env) -> None:
        """``output_dimensionality`` is what keeps the dumped index around a megabyte."""
        env.set(GEMINI_EMBEDDING_MODEL="models/test-embedding", EMBEDDING_DIMENSIONS="64")

        client = llm.embeddings()

        assert client.model.endswith("models/test-embedding")
        assert client.output_dimensionality == 64

    def test_sql_generation_is_deterministic_and_prose_is_not(self, env) -> None:
        """Temperature is a correctness knob for SQL and a style knob for prose."""
        assert llm.chat_model(deterministic=True).temperature == 0.0
        assert llm.chat_model(deterministic=False).temperature > 0.0
