# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from typing import Literal, NamedTuple

from backend.analysis.schemas import AnalysisResult
from backend.validation.schemas import Finding, OccurrenceRef, ValidationResult
from backend.validation.service import ValidationService
from backend.validation.validators.base import (
    Validator,
    ValidatorParametrization,
)

OperatorMatch = Literal["same", "moved", "unmatched"]
"""
The labels of the findings: an operator has a counterpart at the same position
of the other text's operator sequence, at another position or none at all.
"""


class OperatorConsistencyParametrization(ValidatorParametrization):
    preserve_order: bool = True


class _Operator(NamedTuple):
    ref: OccurrenceRef
    text: str
    lemma: str


@ValidationService.register()
class OperatorConsistency(Validator[OperatorConsistencyParametrization]):
    """
    Compare the sequences of operators in the input and output text by lemma.

    Each operator is paired with at most one operator of the other text. With
    `preserve_order`, only operators at the same position of both sequences
    are paired; otherwise operators at the same position are paired first and
    the remaining ones with the first unpaired operator of the same lemma.
    """

    _parametrization = OperatorConsistencyParametrization

    async def run(
        self, input: AnalysisResult, output: AnalysisResult
    ) -> ValidationResult:
        inputs = _operators(input)
        outputs = _operators(output)
        pairs = self._pair(
            [operator.lemma for operator in inputs],
            [operator.lemma for operator in outputs],
        )

        if self.parametrization.preserve_order:
            matches = [
                pairs.get(index) == index
                for index in range(max(len(inputs), len(outputs)))
            ]
        else:
            matches = [index in pairs for index in range(len(inputs))]

        max_operators = max(len(inputs), len(outputs))
        score = len(pairs) / max_operators if max_operators else None

        return ValidationResult(
            metric=self.__class__.__name__,
            parameters=self.parametrization.model_dump(),
            score=score,
            findings=_findings(inputs, outputs, pairs),
            meta={
                "matches": matches,
                "input_operators": [operator.text for operator in inputs],
                "input_operators_lemmatized": [
                    operator.lemma for operator in inputs
                ],
                "output_operators": [operator.text for operator in outputs],
                "output_operators_lemmatized": [
                    operator.lemma for operator in outputs
                ],
            },
        )

    def _pair(self, inputs: list[str], outputs: list[str]) -> dict[int, int]:
        """The index of the paired output operator by input operator index."""
        pairs = {
            index: index
            for index, (a, b) in enumerate(zip(inputs, outputs, strict=False))
            if a == b
        }
        if self.parametrization.preserve_order:
            return pairs

        available = [index not in pairs for index in range(len(outputs))]
        for index, lemma in enumerate(inputs):
            if index in pairs:
                continue
            for other, other_lemma in enumerate(outputs):
                if available[other] and other_lemma == lemma:
                    pairs[index] = other
                    available[other] = False
                    break
        return pairs


def _operators(analysis: AnalysisResult) -> list[_Operator]:
    """The operators of an analysed text in reading order."""
    return [
        _Operator(
            ref=OccurrenceRef(
                layer="operators", sentence=sentence, index=index
            ),
            text=" ".join(tokens[token].text for token in occurrence.tokens),
            lemma=occurrence.lemma,
        )
        for sentence, (tokens, operators) in enumerate(
            (s.tokens, s.operators or []) for s in analysis.sentences
        )
        for index, occurrence in enumerate(operators)
    ]


def _findings(
    inputs: list[_Operator],
    outputs: list[_Operator],
    pairs: dict[int, int],
) -> list[Finding]:
    """
    A finding per pair and per unpaired operator: first along the input
    operators, then for the unpaired output operators.
    """
    findings: list[Finding] = []
    for index, operator in enumerate(inputs):
        other = pairs.get(index)
        if other is None:
            findings.append(
                Finding(label="unmatched", input=[operator.ref], output=[])
            )
        else:
            label: OperatorMatch = "same" if other == index else "moved"
            findings.append(
                Finding(
                    label=label,
                    input=[operator.ref],
                    output=[outputs[other].ref],
                )
            )
    paired = set(pairs.values())
    findings.extend(
        Finding(label="unmatched", input=[], output=[operator.ref])
        for index, operator in enumerate(outputs)
        if index not in paired
    )
    return findings
