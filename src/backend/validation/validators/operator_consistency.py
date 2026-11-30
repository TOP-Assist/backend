# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from itertools import zip_longest
from typing import Self

from typesafe_sdk import AsyncTypeSafeClient, Choice, Noul

from backend.analysis.executor import AnalysisExecutor
from backend.analysis.schemas import OperatorRequest, OperatorResult
from backend.validation.schemas import ValidationRequest, ValidationResult
from backend.validation.service import ValidationService
from backend.validation.validators.base import (
    Validator,
    ValidatorParametrization,
)


class OperatorConsistencyParametrization(ValidatorParametrization):
    preserve_order: bool = True
    use_decision_model: bool = True
    decision_model_threshold: float = 0.5


@ValidationService.register()
class OperatorConsistency(Validator[OperatorConsistencyParametrization]):
    _parametrization = OperatorConsistencyParametrization

    def __init__(
        self,
        parametrization: OperatorConsistencyParametrization,
        analysis_executor: AnalysisExecutor,
    ):
        super().__init__(parametrization)
        self._analysis_executor = analysis_executor

    async def run(self, request: ValidationRequest) -> ValidationResult:
        input_operators = await self._analysis_executor.get_operators(
            OperatorRequest(input=request.input_text)
        )
        output_operators = await self._analysis_executor.get_operators(
            OperatorRequest(input=request.output_text)
        )

        matches, confidences = await self._compare(
            input_operators, output_operators
        )

        max_operators = max(
            len(input_operators.operators), len(output_operators.operators)
        )
        score = sum(matches) / max_operators if max_operators else None

        return ValidationResult(
            metric=self.__class__.__name__,
            parameters=self.parametrization.model_dump(),
            score=score,
            meta={
                "matches": matches,
                "confidences": confidences,
                "input_operators": input_operators.operators,
                "input_operators_lemmatized": input_operators.operators_lemmatized,
                "output_operators": output_operators.operators,
                "output_operators_lemmatized": output_operators.operators_lemmatized,
                "input_occurrences": [
                    occurrence.model_dump()
                    for occurrence in input_operators.occurrences
                ],
                "output_occurrences": [
                    occurrence.model_dump()
                    for occurrence in output_operators.occurrences
                ],
            },
        )

    @classmethod
    def create(
        cls,
        parametrization: OperatorConsistencyParametrization,
        analysis_executor: AnalysisExecutor,
    ) -> Self:
        return cls(parametrization, analysis_executor)

    async def _compare(
        self, inp: OperatorResult, out: OperatorResult
    ) -> tuple[list[bool], list[float] | None]:
        if self.parametrization.use_decision_model:
            async with AsyncTypeSafeClient(
                base_url="http://decision_model:8009", api_key="local"
            ) as client:
                return await self._compare_with_model(
                    client, inp.operators, out.operators
                )

        inputs = inp.operators_lemmatized
        outputs = out.operators_lemmatized
        if self.parametrization.preserve_order:
            return [a == b for a, b in zip_longest(inputs, outputs)], None

        remaining = outputs.copy()
        matches = []
        for operator in inputs:
            found = operator in remaining
            matches.append(found)
            if found:
                remaining.remove(operator)
        return matches, None

    async def _compare_with_model(
        self, client: AsyncTypeSafeClient, inputs: list[str], outputs: list[str]
    ) -> tuple[list[bool], list[float]]:
        threshold = self.parametrization.decision_model_threshold
        matches = []
        confidences = []
        if self.parametrization.preserve_order:
            for inp_op, out_op in zip_longest(inputs, outputs):
                if inp_op is None or out_op is None:
                    matches.append(False)
                    continue
                confidence = await self._decision_with_preserved_order(
                    client, inp_op, out_op
                )
                confidences.append(confidence)
                matches.append(confidence >= threshold)
        else:
            for inp_op in inputs:
                if not outputs:
                    matches.append(False)
                    continue
                matched, confidence = await self._decision_with_arbitrary_order(
                    client, inp_op, outputs
                )
                confidences.append(confidence)
                matches.append(matched is not None and confidence >= threshold)
        return matches, confidences

    @staticmethod
    async def _decision_with_preserved_order(
        client: AsyncTypeSafeClient, inp_op: str, out_op: str
    ) -> float:
        response = await client.system_one(
            state={
                "verb_1": inp_op,
                "verb_2": out_op,
            },
            questions={
                "same_infinitive": Noul(
                    instructions="Do both German verbs share the same infinitive?"
                )
            },
        )

        return response.answers["same_infinitive"].noul

    @staticmethod
    async def _decision_with_arbitrary_order(
        client: AsyncTypeSafeClient, inp_op: str, out_ops: list[str]
    ) -> tuple[str | None, float]:
        response = await client.system_one(
            state={"verb": inp_op},
            questions={
                "match": Choice(
                    instructions="Which candidate shares the same infinitive? If there are several matches, select the earliest one.",
                    criteria={
                        **{verb: verb for verb in out_ops},
                        "no_match": "None of the candidates match.",
                    },
                )
            },
        )

        probabilities = response.answers["match"].probabilities

        matched_op = max(probabilities, key=probabilities.__getitem__)
        matched_probability = probabilities[matched_op]

        return (
            None if matched_op == "no_match" else matched_op,
            matched_probability,
        )
