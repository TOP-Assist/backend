# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.analysis.schemas import AnalysisResult


class ValidationRequest(BaseModel):
    input_text: str = Field(
        ...,
        description="The input text containing the task to be translated.",
    )
    output_text: str = Field(
        ...,
        description="The resulting translation for the input task.",
    )


class OccurrenceRef(BaseModel):
    """An annotation in one of the analysed texts."""

    layer: Literal["operators"] = Field(
        ...,
        description="The list in `Sentence` that the annotation is part of.",
    )
    sentence: int = Field(
        ..., description="The index of the sentence in the analysed text."
    )
    index: int = Field(
        ...,
        description="The index of the annotation in the sentence's `layer`.",
    )


class Finding(BaseModel):
    """
    A statement of a validator about annotations of the input and/or output
    text, e.g. that an operator of the input text is missing in the output.
    """

    label: str = Field(
        ...,
        description="What the validator found; each validator has its labels.",
    )
    input: list[OccurrenceRef] = Field(
        ..., description="The annotations in the input text concerned."
    )
    output: list[OccurrenceRef] = Field(
        ..., description="The annotations in the output text concerned."
    )


class ValidationResult(BaseModel):
    """Translation Validation Result for a single metric"""

    metric: str = Field(
        ...,
        description="The validation metric for which the score is reported",
    )

    score: float | None = Field(
        ...,
        description="Metric score, or null when the metric does not apply.",
    )

    parameters: dict[str, Any] = Field(
        ...,
        description="Parametrization of the validation function used.",
    )

    findings: list[Finding] = Field(
        ...,
        description="What the metric found in the analysed texts.",
    )

    meta: dict[str, Any] = Field(
        ...,
        description="Additional metadata that might be relevant for a specific evaluation metric.",
    )


class TranslationValidation(BaseModel):
    """Translation Validation Result for all metrics for one Translation"""

    input: AnalysisResult = Field(
        ...,
        description="The analysis of the input text that findings refer to.",
    )
    output: AnalysisResult = Field(
        ...,
        description="The analysis of the output text that findings refer to.",
    )
    results: dict[str, ValidationResult] = Field(default_factory=dict)
    inserted_id: str | None = None
