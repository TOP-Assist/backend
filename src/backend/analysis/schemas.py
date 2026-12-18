# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Object definitions for text analysis functionality."""

from typing import Literal, Self

from limes.analyzers.de.barriers import GermanBarrier
from limes.models import Barrier
from pydantic import BaseModel, Field, model_validator

from backend.parlance.schemas import ParlanceWord

_SENTENCE_SCOPED_BARRIERS = frozenset({GermanBarrier.LONG_SENTENCE.value.title})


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

    @classmethod
    def from_limes_barrier(cls, barrier: Barrier) -> Self:
        """
        Create a `BarrierType` instance based on `limes` output, supplementing
        missing information not covered by `limes` (i.e. `scope`).
        """
        return cls(
            id=barrier.title,
            title=barrier.title,
            category=barrier.category.value,
            description=barrier.description,
            suggestion=barrier.suggested_improvement,
            scope=(
                "sentence"
                if barrier.title in _SENTENCE_SCOPED_BARRIERS
                else "tokens"
            ),
        )


class OperatorDescription(BaseModel):
    operator: str
    definition: str


class TokenHighlight(BaseModel):
    """
    A token to be highlighted in a given source text.
    """

    start: int = Field(
        ...,
        description="Index of first character of token in the source string.",
    )
    end: int = Field(
        ...,
        description="Index after the last character of the token.",
    )
    token: str = Field(
        ...,
        description="The character sequence of the token.",
    )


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


class AnalysisRequest(BaseModel):
    """A user request for text complexity analysis."""

    text: str
    parlance_words: list[ParlanceWord] | None = None
    check_barriers: bool = True

    @model_validator(mode="after")
    def check_analysis_is_requested(self) -> Self:
        """
        Ensure that the request actually contains a request for analysis to rule
        out cases where the client sends a request that contains no parlance
        and asks to omit barrier analysis.
        """
        if self.parlance_words is None and not self.check_barriers:
            raise ValueError(
                "The request requested neither parlance nor barrier analysis."
            )
        return self


class AnalysisResult(BaseModel):
    """The result of a text complexity analysis."""

    sentences: list[Sentence]
    barrier_types: dict[str, BarrierType] = Field(
        ...,
        description="All barrier types that occur in `sentences`, by `id`.",
    )


class OperatorRequest(BaseModel):
    input: str = Field(
        ...,
        description="The input text in which the Operators should be identified.",
    )


class OperatorResult(BaseModel):
    operators: list[str] = Field(
        ..., description="Resulting list of operators found in a given input."
    )

    operators_lemmatized: list[str] = Field(
        ...,
        description="Resulting list of operator-lemmas found in a given input.",
    )

    occurrences: list[TokenHighlight] = Field(
        ...,
        description="Highlighting indicators for Operators in a given input.s",
    )
