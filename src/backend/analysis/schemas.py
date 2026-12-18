# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Object definitions for text analysis functionality."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from backend.parlance.schemas import ParlanceWord


class BarrierType(BaseModel):
    """
    A type of text barrier, e.g. passive voice. Occurrences of barriers refer
    to their type via `id`.
    """

    id: str = Field(
        ...,
        description=(
            "Stable identifier of the barrier type. Currently identical to "
            "the title, which the analyzer guarantees to be unique."
        ),
    )
    title: str
    category: str
    description: str
    suggestion: str
    scope: Literal["tokens", "sentence"] = Field(
        ...,
        description=(
            "Whether the barrier concerns individual tokens or the sentence "
            "as a whole (e.g. a long sentence). Clients should visualize "
            "sentence-scoped barriers at the sentence level instead of "
            "highlighting each of their tokens."
        ),
    )


class OperatorDescription(BaseModel):
    """An operator, i.e. a verb that states what a task asks for."""

    id: str = Field(
        ...,
        description=(
            "Stable identifier of the operator that occurrences refer to. "
            "Currently identical to `operator`."
        ),
    )
    operator: str
    definition: str


class Token(BaseModel):
    """
    A token of an analyzed text. Concatenating `text + whitespace` of all
    tokens of all sentences reproduces the analyzed text exactly.
    """

    text: str
    whitespace: str = Field(
        ...,
        description="The whitespace directly following the token, if any.",
    )


class BarrierOccurrence(BaseModel):
    """A single occurrence of a barrier within a sentence."""

    type: str = Field(..., description="The `id` of the barrier's type.")
    tokens: list[int] = Field(
        ...,
        description=(
            "Sorted indices of the affected tokens in the sentence's `tokens`."
        ),
    )


class OperatorOccurrence(BaseModel):
    """A single occurrence of an operator within a sentence."""

    operator: str = Field(..., description="The `id` of the operator.")
    lemma: str = Field(
        ...,
        description="The lemma by which the occurrence was matched.",
    )
    tokens: list[int] = Field(
        ...,
        description=(
            "Sorted indices of the operator's tokens in the sentence's `tokens`."
        ),
    )


class Sentence(BaseModel):
    """A sentence of an analyzed text, as well as its analysis results."""

    tokens: list[Token]
    barriers: list[BarrierOccurrence] | None = Field(
        ...,
        description="Barriers in the sentence; None if not requested.",
    )
    parlance: list[int] | None = Field(
        ...,
        description=(
            "Sorted indices of tokens in `tokens` that are parlance words; "
            "None if not requested."
        ),
    )
    operators: list[OperatorOccurrence] | None = Field(
        ...,
        description="Operators in the sentence; None if not requested.",
    )


class AnalysisRequest(BaseModel):
    """A user request for text complexity analysis."""

    text: str
    parlance_words: list[ParlanceWord] | None = None
    check_barriers: bool = True
    check_operators: bool = False

    @model_validator(mode="after")
    def check_analysis_is_requested(self) -> Self:
        """
        Ensure that the request actually asks for at least one analysis, to
        rule out requests that omit parlance, barrier and operator analysis.
        """
        if (
            self.parlance_words is None
            and not self.check_barriers
            and not self.check_operators
        ):
            raise ValueError(
                "The request requested neither parlance, barrier nor "
                "operator analysis."
            )
        return self


class AnalysisResult(BaseModel):
    """The result of a text complexity analysis."""

    sentences: list[Sentence]
    barrier_types: dict[str, BarrierType] = Field(
        ...,
        description="All barrier types that occur in `sentences`, by `id`.",
    )
    operator_definitions: dict[str, OperatorDescription] = Field(
        ...,
        description="All operators that occur in `sentences`, by `id`.",
    )
