# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Tests for the structured (sentence/token) analysis result."""

import pytest
from conftest import (
    DECOMPOSED_VERB,
    LONG_SENTENCE,
    PASSIVE,
    all_words_if_longer_than,
    tokens_with_texts,
)

from backend.analysis.schemas import AnalysisResult, BarrierType
from backend.analysis.service import AnalysisService
from backend.parlance.schemas import ParlanceWord

PASSIVE_TEXT = "Das ist gut. Ich werde zum Essen nach unten gerufen."


def rebuild(result: AnalysisResult) -> str:
    return "".join(
        token.text + token.whitespace
        for sentence in result.sentences
        for token in sentence.tokens
    )


def token_texts(result: AnalysisResult, sentence: int) -> list[str]:
    return [token.text for token in result.sentences[sentence].tokens]


@pytest.fixture
def service(parser, make_analyzer) -> AnalysisService:
    return AnalysisService(
        parser=parser,
        operators=[],
        analyzer=make_analyzer(
            rules=[
                (PASSIVE, tokens_with_texts("werde", "gerufen")),
                (LONG_SENTENCE, all_words_if_longer_than(7)),
            ],
            supported=[PASSIVE, LONG_SENTENCE, DECOMPOSED_VERB],
        ),
        sentence_scoped_barriers={LONG_SENTENCE.title},
    )


class TestTokenization:
    @pytest.mark.parametrize(
        "text",
        [
            PASSIVE_TEXT,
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
        # Act
        result = service.analyze(PASSIVE_TEXT)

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
    def test_barrier_references_sentence_local_token_indices(self, service):
        # Act
        result = service.analyze(PASSIVE_TEXT)

        # Assert
        assert result.sentences[0].barriers == []
        [barrier] = result.sentences[1].barriers or []
        assert barrier.type == PASSIVE.title
        assert [token_texts(result, 1)[i] for i in barrier.tokens] == [
            "werde",
            "gerufen",
        ]

    def test_token_indices_are_sorted_and_unique(self, parser, make_analyzer):
        # Arrange
        service = AnalysisService(
            parser=parser,
            operators=[],
            analyzer=make_analyzer(
                rules=[
                    (PASSIVE, tokens_with_texts("gerufen", "werde", "werde"))
                ]
            ),
        )

        # Act
        result = service.analyze(PASSIVE_TEXT)

        # Assert
        [barrier] = result.sentences[1].barriers or []
        assert barrier.tokens == [1, 6]

    def test_result_contains_only_types_that_occur(self, service):
        # Act
        result = service.analyze(PASSIVE_TEXT)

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

    def test_configured_types_are_sentence_scoped(self, service):
        # Arrange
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

    def test_barriers_are_none_when_not_requested(self, service):
        # Act
        result = service.analyze(
            PASSIVE_TEXT,
            check_barriers=False,
            parlance_words=[],
        )

        # Assert
        assert all(s.barriers is None for s in result.sentences)
        assert result.barrier_types == {}


class TestParlance:
    def test_parlance_references_sentence_local_token_indices(self, service):
        # Arrange
        parlance_words = [ParlanceWord(word="Essen", pos_tag="NOUN")]

        # Act
        result = service.analyze(PASSIVE_TEXT, parlance_words=parlance_words)

        # Assert
        assert result.sentences[0].parlance == []
        assert result.sentences[1].parlance == [3]

    def test_parlance_indices_are_sorted_and_unique(self, service):
        # Arrange
        text = "Essen und Essen."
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
        result = service.analyze(PASSIVE_TEXT)

        # Assert
        assert all(s.parlance is None for s in result.sentences)

    def test_analysis_requires_at_least_one_operation(self, service):
        # Act & Assert
        with pytest.raises(ValueError):
            service.analyze(PASSIVE_TEXT, check_barriers=False)


class TestBarrierCatalog:
    def test_catalog_lists_all_supported_types_with_scope(self, service):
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
