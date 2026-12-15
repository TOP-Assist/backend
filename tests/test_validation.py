# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Tests for validating a translation on the analyses of both texts."""

import asyncio
from types import SimpleNamespace

import pytest

from backend.analysis.schemas import (
    AnalysisResult,
    OperatorDescription,
    OperatorOccurrence,
    Sentence,
    Token,
)
from backend.validation.schemas import (
    Finding,
    OccurrenceRef,
    ValidationRequest,
)
from backend.validation.service import ValidationService
from backend.validation.validators.operator_consistency import (
    OperatorConsistency,
    OperatorConsistencyParametrization,
)


def analysed(*sentences: list[str]) -> AnalysisResult:
    """
    An analysed text whose sentences consist of nothing but operators, given
    by their lemmas. Each lemma is its own operator.
    """
    return AnalysisResult(
        sentences=[
            Sentence(
                tokens=[Token(text=lemma, whitespace=" ") for lemma in lemmas],
                barriers=None,
                parlance=None,
                operators=[
                    OperatorOccurrence(operator=lemma, lemma=lemma, tokens=[i])
                    for i, lemma in enumerate(lemmas)
                ],
            )
            for lemmas in sentences
        ],
        barrier_types={},
        operator_definitions={
            lemma: OperatorDescription(
                id=lemma, operator=lemma, definition="Definition"
            )
            for lemmas in sentences
            for lemma in lemmas
        },
    )


def ref(sentence: int, index: int) -> OccurrenceRef:
    return OccurrenceRef(layer="operators", sentence=sentence, index=index)


def same(input: OccurrenceRef, output: OccurrenceRef) -> Finding:
    return Finding(label="same", input=[input], output=[output])


def moved(input: OccurrenceRef, output: OccurrenceRef) -> Finding:
    return Finding(label="moved", input=[input], output=[output])


def unmatched_input(input: OccurrenceRef) -> Finding:
    return Finding(label="unmatched", input=[input], output=[])


def unmatched_output(output: OccurrenceRef) -> Finding:
    return Finding(label="unmatched", input=[], output=[output])


def validate(preserve_order: bool, input, output):
    validator = OperatorConsistency(
        OperatorConsistencyParametrization(preserve_order=preserve_order)
    )
    return asyncio.run(validator.run(input, output))


class TestOperatorConsistencyWithOrder:
    def test_operators_match_by_position(self):
        result = validate(
            True,
            analysed(["nennen", "erläutern"]),
            analysed(["nennen", "beschreiben"]),
        )

        assert result.score == 0.5
        assert result.findings == [
            same(ref(0, 0), ref(0, 0)),
            unmatched_input(ref(0, 1)),
            unmatched_output(ref(0, 1)),
        ]
        assert result.meta == {
            "matches": [True, False],
            "input_operators": ["nennen", "erläutern"],
            "input_operators_lemmatized": ["nennen", "erläutern"],
            "output_operators": ["nennen", "beschreiben"],
            "output_operators_lemmatized": ["nennen", "beschreiben"],
        }

    def test_swapped_operators_do_not_match(self):
        result = validate(
            True,
            analysed(["nennen", "erläutern"]),
            analysed(["erläutern", "nennen"]),
        )

        assert result.score == 0
        assert [finding.label for finding in result.findings] == [
            "unmatched"
        ] * 4

    def test_extra_output_operators_count_as_mismatches(self):
        result = validate(
            True,
            analysed(["nennen"]),
            analysed(["nennen", "erläutern"]),
        )

        assert result.score == 0.5
        assert result.meta["matches"] == [True, False]


class TestOperatorConsistencyWithoutOrder:
    def test_swapped_operators_are_moved(self):
        result = validate(
            False,
            analysed(["nennen", "erläutern"]),
            analysed(["erläutern", "nennen"]),
        )

        assert result.score == 1
        assert result.findings == [
            moved(ref(0, 0), ref(0, 1)),
            moved(ref(0, 1), ref(0, 0)),
        ]
        assert result.meta["matches"] == [True, True]

    def test_operators_at_the_same_position_are_paired_first(self):
        result = validate(
            False,
            analysed(["nennen", "nennen"]),
            analysed(["erläutern", "nennen"]),
        )

        assert result.score == 0.5
        assert result.findings == [
            unmatched_input(ref(0, 0)),
            same(ref(0, 1), ref(0, 1)),
            unmatched_output(ref(0, 0)),
        ]
        assert result.meta["matches"] == [False, True]

    def test_each_operator_is_paired_at_most_once(self):
        result = validate(
            False,
            analysed(["nennen", "nennen"]),
            analysed(["erläutern", "erläutern", "nennen"]),
        )

        assert result.findings == [
            moved(ref(0, 0), ref(0, 2)),
            unmatched_input(ref(0, 1)),
            unmatched_output(ref(0, 0)),
            unmatched_output(ref(0, 1)),
        ]
        assert result.score == pytest.approx(1 / 3)


class TestOperatorConsistency:
    def test_references_point_into_sentences(self):
        result = validate(
            False,
            analysed(["nennen"], ["erläutern"]),
            analysed(["erläutern", "nennen"]),
        )

        assert result.findings == [
            moved(ref(0, 0), ref(0, 1)),
            moved(ref(1, 0), ref(0, 0)),
        ]

    def test_operators_are_compared_by_lemma(self):
        # Both texts use the same operator, but in different forms.
        input = analysed(["erläutern"])
        output = analysed(["erläutere"])
        output.sentences[0].operators[0].operator = "erläutern"  # pyright: ignore[reportOptionalSubscript]

        result = validate(True, input, output)

        assert result.score == 0

    def test_score_is_none_without_operators(self):
        result = validate(True, analysed(), analysed([]))

        assert result.score is None
        assert result.findings == []


class FakeExecutor:
    def __init__(self, results: dict[str, AnalysisResult]):
        self.results = results
        self.calls: list[dict] = []

    async def analyze(self, text: str, **options) -> AnalysisResult:
        self.calls.append({"text": text, **options})
        return self.results[text]


class FakeCollection:
    def __init__(self):
        self.documents: list[dict] = []

    async def insert_one(self, document: dict):
        self.documents.append(document)
        return SimpleNamespace(inserted_id="validation-id")


class TestValidationService:
    @pytest.fixture
    def run(self):
        executor = FakeExecutor(
            {
                "Nennen Sie.": analysed(["nennen"]),
                "Nenne.": analysed(["nennen"]),
            }
        )
        collection = FakeCollection()
        service = ValidationService(
            collection=collection,  # pyright: ignore[reportArgumentType]
            analysis_executor=executor,  # pyright: ignore[reportArgumentType]
        )
        validation = asyncio.run(
            service.run(
                ValidationRequest(
                    input_text="Nennen Sie.", output_text="Nenne."
                )
            )
        )
        return SimpleNamespace(
            validation=validation, executor=executor, collection=collection
        )

    def test_each_text_is_analysed_once_for_operators(self, run):
        assert run.executor.calls == [
            {
                "text": "Nennen Sie.",
                "check_barriers": False,
                "check_operators": True,
            },
            {
                "text": "Nenne.",
                "check_barriers": False,
                "check_operators": True,
            },
        ]

    def test_response_contains_both_analyses_and_all_validators(self, run):
        assert run.validation.input == analysed(["nennen"])
        assert run.validation.output == analysed(["nennen"])
        assert set(run.validation.results) == {
            "operator_consistency_deterministic_with_order",
            "operator_consistency_deterministic_without_order",
        }
        assert run.validation.inserted_id == "validation-id"

    def test_only_the_results_are_stored(self, run):
        [document] = run.collection.documents

        assert set(document) == {"results", "inserted_id"}
        assert document["inserted_id"] is None
