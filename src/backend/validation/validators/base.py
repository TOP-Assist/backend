# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pydantic import BaseModel

from backend.analysis.schemas import AnalysisResult
from backend.validation.schemas import ValidationResult


class ValidatorParametrization(BaseModel):
    pass


P = TypeVar("P", bound=ValidatorParametrization)


class Validator(ABC, Generic[P]):  # noqa: UP046
    """
    Evaluate a translation against one metric using its configured parameters,
    based on the analyses of the input and the output text.
    """

    _parametrization: P

    def __init__(self, parametrization: P):
        self.parametrization = parametrization

    @abstractmethod
    async def run(
        self, input: AnalysisResult, output: AnalysisResult
    ) -> ValidationResult: ...

    def get_parametrization(self) -> P:
        return self._parametrization
