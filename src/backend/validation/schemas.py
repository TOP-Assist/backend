# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from typing import Any

from pydantic import BaseModel, Field


class ValidationRequest(BaseModel):
    input_text: str = Field(
        ...,
        description="The input text containing the task to be translated.",
    )
    output_text: str = Field(
        ...,
        description="The resulting translation for the input task.",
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

    meta: dict[str, Any] = Field(
        ...,
        description="Additional metadata that might be relevant for a specific evaluation metric.",
    )


class TranslationValidation(BaseModel):
    """Translation Validation Result for all metrics for one Translation"""

    results: dict[str, ValidationResult] = Field(default_factory=dict)
    translation_id: str | None = Field(
        default=None,
        description="Optional reference reserved for a persisted translation.",
    )
    inserted_id: str | None = None
