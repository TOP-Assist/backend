# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Tests for the structured (sentence/token) analysis result."""

from collections.abc import Callable, Collection, Sequence

import pytest
from conftest import (
    DECOMPOSED_VERB,
    LONG_SENTENCE,
    PASSIVE,
    DetectionRule,
    all_words_if_longer_than,
    tokens_with_texts,
)
from limes.models import BarrierTemplate

from backend.analysis.schemas import AnalysisResult, BarrierType
from backend.analysis.service import AnalysisService
from backend.parlance.schemas import ParlanceWord

# For tests whose outcome does not depend on what the text says.
ANY_TEXT = "Ein beliebiger Text. Sein Inhalt spielt keine Rolle."


def rebuild(result: AnalysisResult) -> str:
    return "".join(
        token.text + token.whitespace
        for sentence in result.sentences
        for token in sentence.tokens
    )


def token_texts(result: AnalysisResult, sentence: int) -> list[str]:
    return [token.text for token in result.sentences[sentence].tokens]


@pytest.fixture
def make_service(parser, make_analyzer) -> Callable[..., AnalysisService]:
    """
    Build a service with exactly the barrier rules, supported barrier types
    and sentence-scoped types that a test relies on.
    """

    def factory(
        *,
        rules: Sequence[tuple[BarrierTemplate, DetectionRule]] = (),
        supported: Sequence[BarrierTemplate] | None = None,
        sentence_scoped: Collection[str] = (),
    ) -> AnalysisService:
        return AnalysisService(
            parser=parser,
            operators=[],
            analyzer=make_analyzer(rules=rules, supported=supported),
            sentence_scoped_barriers=sentence_scoped,
        )

    return factory


@pytest.fixture
def service(make_service) -> AnalysisService:
    """A service without any barrier rules."""
    return make_service()


class TestTokenization:
    @pytest.mark.parametrize(
        "text",
        [
            ANY_TEXT,
            "  Führende Leerzeichen.  Doppelte Leerzeichen!",
            "Absatz eins.\n\nAbsatz zwei.\nZeilenumbruch.\n",
            "Emoji 😀 im Satz. Und danach 👍🏽 noch einer.",
            "Ohne Satzzeichen am Ende",
            "   ",
            "",
        ],
    )
    def test_tokens_rebuild_the_input_exactly(self, service, text):
        # Act
        result = service.analyze(text)

        # Assert
        assert rebuild(result) == text

    def test_text_is_split_into_sentences(self, service):
        # Arrange
        text = "Das ist gut. Ich werde zum Essen nach unten gerufen."

        # Act
        result = service.analyze(text)

        # Assert
        assert len(result.sentences) == 2
        assert token_texts(result, 0) == ["Das", "ist", "gut", "."]
        assert result.sentences[0].tokens[2].whitespace == ""
        assert result.sentences[0].tokens[3].whitespace == " "

    def test_empty_text_has_no_sentences(self, service):
        # Act
        result = service.analyze("")

        # Assert
        assert result.sentences == []


class TestBarriers:
    def test_barrier_references_sentence_local_token_indices(
        self, make_service
    ):
        # Arrange
        service = make_service(
            rules=[(PASSIVE, tokens_with_texts("werde", "gerufen"))]
        )
        text = "Das ist gut. Ich werde zum Essen nach unten gerufen."

        # Act
        result = service.analyze(text)

        # Assert
        assert result.sentences[0].barriers == []
        [barrier] = result.sentences[1].barriers or []
        assert barrier.type == PASSIVE.title
        assert [token_texts(result, 1)[i] for i in barrier.tokens] == [
            "werde",
            "gerufen",
        ]

    def test_token_indices_are_sorted_and_unique(self, make_service):
        # Arrange
        service = make_service(
            rules=[(PASSIVE, tokens_with_texts("gerufen", "werde", "werde"))]
        )
        text = "Ich werde zum Essen nach unten gerufen."

        # Act
        result = service.analyze(text)

        # Assert
        [barrier] = result.sentences[0].barriers or []
        assert barrier.tokens == [1, 6]

    def test_result_contains_only_types_that_occur(self, make_service):
        # Arrange
        service = make_service(
            rules=[(PASSIVE, tokens_with_texts("werde", "gerufen"))],
            supported=[PASSIVE, LONG_SENTENCE, DECOMPOSED_VERB],
        )
        text = "Ich werde zum Essen nach unten gerufen."

        # Act
        result = service.analyze(text)

        # Assert
        assert result.barrier_types == {
            PASSIVE.title: BarrierType(
                id=PASSIVE.title,
                title=PASSIVE.title,
                category=PASSIVE.category.value,
                description=PASSIVE.to_barrier().description,
                suggestion=PASSIVE.suggested_improvement,
                scope="tokens",
            )
        }

    def test_configured_types_are_sentence_scoped(self, make_service):
        # Arrange
        service = make_service(
            rules=[(LONG_SENTENCE, all_words_if_longer_than(7))],
            sentence_scoped={LONG_SENTENCE.title},
        )
        text = (
            "Das ist ein Satz mit sehr sehr sehr sehr sehr sehr sehr sehr sehr "
            "vielen Wörtern darin."
        )

        # Act
        result = service.analyze(text)

        # Assert
        [barrier] = result.sentences[0].barriers or []
        assert barrier.type == LONG_SENTENCE.title
        assert result.barrier_types[LONG_SENTENCE.title].scope == "sentence"

    def test_barriers_are_none_when_not_requested(self, make_service):
        # Arrange
        service = make_service(
            rules=[(PASSIVE, tokens_with_texts("werde", "gerufen"))]
        )
        # The rule would find a barrier in this text if barriers were requested.
        text = "Ich werde zum Essen nach unten gerufen."

        # Act
        result = service.analyze(text, check_barriers=False, parlance_words=[])

        # Assert
        assert all(s.barriers is None for s in result.sentences)
        assert result.barrier_types == {}


class TestParlance:
    def test_parlance_references_sentence_local_token_indices(self, service):
        # Arrange
        text = "Das ist gut. Ich werde zum Essen nach unten gerufen."
        # The fake tagger tags capitalized words such as "Essen" as nouns.
        parlance_words = [ParlanceWord(word="Essen", pos_tag="NOUN")]

        # Act
        result = service.analyze(text, parlance_words=parlance_words)

        # Assert
        assert result.sentences[0].parlance == []
        assert result.sentences[1].parlance == [3]

    def test_parlance_indices_are_sorted_and_unique(self, service):
        # Arrange
        text = "Essen und Essen."
        # The fake tagger tags capitalized words such as "Essen" as nouns.
        parlance_words = [
            ParlanceWord(word="essen", pos_tag="NOUN"),
            ParlanceWord(word="Essen", pos_tag="NOUN"),
        ]

        # Act
        result = service.analyze(text, parlance_words=parlance_words)

        # Assert
        assert result.sentences[0].parlance == [0, 2]

    def test_parlance_is_none_when_not_requested(self, service):
        # Act
        result = service.analyze(ANY_TEXT)

        # Assert
        assert all(s.parlance is None for s in result.sentences)

    def test_analysis_requires_at_least_one_operation(self, service):
        # Act & Assert
        with pytest.raises(ValueError):
            service.analyze(ANY_TEXT, check_barriers=False)


class TestBarrierCatalog:
    def test_catalog_lists_all_supported_types_with_scope(self, make_service):
        # Arrange
        service = make_service(
            supported=[PASSIVE, LONG_SENTENCE, DECOMPOSED_VERB],
            sentence_scoped={LONG_SENTENCE.title},
        )

        # Act
        catalog = service.get_barrier_definitions()

        # Assert
        assert [(t.id, t.scope) for t in catalog] == [
            (PASSIVE.title, "tokens"),
            (LONG_SENTENCE.title, "sentence"),
            (DECOMPOSED_VERB.title, "tokens"),
        ]
        assert all(t.suggestion for t in catalog)

    def test_duplicate_titles_are_rejected(self, parser, make_analyzer):
        # Arrange
        analyzer = make_analyzer(supported=[PASSIVE, PASSIVE])

        # Act & Assert
        with pytest.raises(ValueError, match="unique"):
            AnalysisService(parser=parser, operators=[], analyzer=analyzer)

    def test_unknown_sentence_scoped_titles_are_rejected(
        self, parser, make_analyzer
    ):
        # Arrange
        analyzer = make_analyzer(supported=[PASSIVE])
        unknown_titles = {"Gibt es nicht"}

        # Act & Assert
        with pytest.raises(ValueError, match="Unknown"):
            AnalysisService(
                parser=parser,
                operators=[],
                analyzer=analyzer,
                sentence_scoped_barriers=unknown_titles,
            )
