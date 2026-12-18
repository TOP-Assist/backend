# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Tests for the structured (sentence/token) analysis result."""

import asyncio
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
from pydantic import ValidationError

from backend.analysis.errors import OperatorsUnavailableError
from backend.analysis.executor import AnalysisExecutor
from backend.analysis.operators import load_operator_descriptions
from backend.analysis.schemas import (
    AnalysisRequest,
    AnalysisResult,
    BarrierType,
    OperatorDescription,
    OperatorOccurrence,
)
from backend.analysis.service import AnalysisService
from backend.parlance.schemas import ParlanceWord

# For tests whose outcome does not depend on what the text says.
ANY_TEXT = "Ein beliebiger Text. Sein Inhalt spielt keine Rolle."


def operator(name: str) -> OperatorDescription:
    return OperatorDescription(
        id=name, operator=name, definition=f"{name} halt"
    )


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
    Build a service with exactly the barrier rules, supported barrier types,
    sentence-scoped types and operators that a test relies on.
    """

    def factory(
        *,
        rules: Sequence[tuple[BarrierTemplate, DetectionRule]] = (),
        supported: Sequence[BarrierTemplate] | None = None,
        sentence_scoped: Collection[str] = (),
        operators: Sequence[OperatorDescription] = (),
    ) -> AnalysisService:
        return AnalysisService(
            parser=parser,
            operators=list(operators),
            analyzer=make_analyzer(rules=rules, supported=supported),
            sentence_scoped_barriers=sentence_scoped,
        )

    return factory


@pytest.fixture
def service(make_service) -> AnalysisService:
    """A service without any barrier rules or operators."""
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


def analyze_operators(service: AnalysisService, text: str) -> AnalysisResult:
    return service.analyze(text, check_barriers=False, check_operators=True)


class TestOperators:
    def test_operators_reference_catalog_entries_and_tokens(self, make_service):
        # Arrange
        service = make_service(
            operators=[
                operator("analysieren"),
                operator("erläutern"),
                operator("nennen"),
            ]
        )
        # The fake tagger tags "Analysieren" as a noun, but its lemma is the
        # operator itself. "erläutere" and "nenne" are tagged as verbs, so
        # they match their operators by stem.
        text = (
            "Analysieren Sie den Text. Bitte erläutere den Versuch und nenne "
            "zwei Beispiele."
        )

        # Act
        result = analyze_operators(service, text)

        # Assert
        assert result.sentences[0].operators == [
            OperatorOccurrence(
                operator="analysieren", lemma="analysieren", tokens=[0]
            )
        ]
        assert result.sentences[1].operators == [
            OperatorOccurrence(
                operator="erläutern", lemma="erläutere", tokens=[1]
            ),
            OperatorOccurrence(operator="nennen", lemma="nenne", tokens=[5]),
        ]

    def test_stems_only_match_verbs(self, make_service):
        # Arrange
        service = make_service(operators=[operator("nennen")])
        # "Nenne" could only match "nennen" by stem, but the fake tagger tags
        # capitalized words as nouns.
        text = "Nenne zwei Beispiele."

        # Act
        result = analyze_operators(service, text)

        # Assert
        assert result.sentences[0].operators == []

    def test_multi_word_operators_are_matched_word_by_word(self, make_service):
        # Arrange
        service = make_service(operators=[operator("Stellung nehmen")])
        # Existing behavior: each word of "Stellung nehmen" counts on its own.
        # The fake tagger's lemmas are the lowercased words, e.g. "stellung".
        text = "Nehmen Sie Stellung."

        # Act
        result = analyze_operators(service, text)

        # Assert
        assert result.sentences[0].operators == [
            OperatorOccurrence(
                operator="Stellung nehmen", lemma="nehmen", tokens=[0]
            ),
            OperatorOccurrence(
                operator="Stellung nehmen", lemma="stellung", tokens=[2]
            ),
        ]

    def test_result_contains_only_definitions_that_occur(self, make_service):
        # Arrange
        service = make_service(
            operators=[operator("erläutern"), operator("nennen")]
        )
        text = "Bitte erläutere das."

        # Act
        result = analyze_operators(service, text)

        # Assert
        assert list(result.operator_definitions) == ["erläutern"]
        definition = result.operator_definitions["erläutern"]
        assert definition.id == definition.operator == "erläutern"
        assert definition.definition

    def test_operators_are_none_when_not_requested(self, make_service):
        # Arrange
        service = make_service(operators=[operator("nennen")])
        # The operator would be found in this text if operators were requested.
        text = "Bitte nenne zwei Beispiele."

        # Act
        result = service.analyze(text)

        # Assert
        assert all(s.operators is None for s in result.sentences)
        assert result.operator_definitions == {}

    def test_operators_can_be_requested_on_their_own(self, service):
        # Act
        result = analyze_operators(service, ANY_TEXT)

        # Assert
        assert all(s.barriers is None for s in result.sentences)
        assert all(s.parlance is None for s in result.sentences)

    def test_installed_operators_are_identified_by_name(self):
        # Act
        operators = load_operator_descriptions()

        # Assert
        assert operators
        assert all(operator.id == operator.operator for operator in operators)

    def test_operators_cannot_be_requested_without_operators(self):
        # Arrange
        executor = AnalysisExecutor(
            pool=None,  # pyright: ignore[reportArgumentType]
            barrier_definitions=[],
            operator_descriptions=[],
        )

        # Act & Assert
        with pytest.raises(OperatorsUnavailableError):
            asyncio.run(executor.analyze("Nennen Sie.", check_operators=True))


class TestAnalysisRequest:
    def test_operators_alone_are_a_valid_request(self):
        # Act
        request = AnalysisRequest(
            text="Text", check_barriers=False, check_operators=True
        )

        # Assert
        assert request.check_operators

    def test_a_request_without_any_analysis_is_rejected(self):
        # Act & Assert
        with pytest.raises(ValidationError):
            AnalysisRequest(text="Text", check_barriers=False)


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
