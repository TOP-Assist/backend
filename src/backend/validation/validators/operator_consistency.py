# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from itertools import zip_longest
from typing import Self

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

        matches = self._compare(input_operators, output_operators)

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

    def _compare(self, inp: OperatorResult, out: OperatorResult) -> list[bool]:
        inputs = inp.operators_lemmatized
        outputs = out.operators_lemmatized
        if self.parametrization.preserve_order:
            return [a == b for a, b in zip_longest(inputs, outputs)]

        remaining = outputs.copy()
        matches = []
        for operator in inputs:
            found = operator in remaining
            matches.append(found)
            if found:
                remaining.remove(operator)
        return matches
