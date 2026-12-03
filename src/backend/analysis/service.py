# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Service class for text analysis functionality."""

from collections.abc import Collection, Iterable, Sequence

import polars as pl
from limes import Text
from limes.analyzers.base import BaseAnalyzer
from limes.models import Barrier
from limes.parsers import SpacyParser
from limes.protocols import TokenProtocol
from nltk import Cistem

from backend.analysis.schemas import (
    AnalysisResult,
    BarrierOccurrence,
    BarrierType,
    OperatorDescription,
    OperatorRequest,
    OperatorResult,
    Token,
    TokenHighlight,
)
from backend.analysis.schemas import Sentence as SentenceResult
from backend.parlance.schemas import ParlanceWord


class AnalysisService:
    """
    Service for analyzing texts with respect to barriers and parlance words.

    Parameters
    ----------
    parser : SpacyParser
        The parser used to split texts into sentences and tokens.
    analyzer : BaseAnalyzer
        The analyzer used for barrier detection. The titles of its supported
        barriers serve as barrier type identifiers and must be unique.
    sentence_scoped_barriers : Collection[str]
        Titles of barrier types that concern a sentence as a whole rather than
        individual tokens (e.g. "long sentence").
    """

    stemmer = Cistem()

    def __init__(
        self,
        parser: SpacyParser,
        analyzer: BaseAnalyzer,
        *,
        sentence_scoped_barriers: Collection[str] = (),
    ) -> None:
        self._parser = parser
        self._analyzer = analyzer
        self._sentence_scoped_barriers = frozenset(sentence_scoped_barriers)
        self._barrier_types = self._build_barrier_types(
            analyzer.supported_barriers
        )

        operators: list[tuple[str, str]] = (
            pl.read_csv(
                "src/backend/analysis/resources/operators.csv", separator=";"
            )
            .select("Operator", "Definition")
            .rows()
        )

        self.operators: list[OperatorDescription] = [
            OperatorDescription(operator=operator, definition=definition)
            for (operator, definition) in operators
        ]

        self._operators_lemmatized = [
            token.lemma_.casefold()
            for doc in self._parser._nlp.pipe(
                op.operator for op in self.operators
            )
            for token in doc
        ]

        self._operators_stemmed = [
            self.stemmer.stem(op) for op in self._operators_lemmatized
        ]

    def _build_barrier_types(
        self,
        barriers: Iterable[Barrier],
    ) -> dict[str, BarrierType]:
        types: dict[str, BarrierType] = {}
        for barrier in barriers:
            if barrier.title in types:
                raise ValueError(
                    "Barrier titles must be unique, but "
                    f"'{barrier.title}' occurs more than once."
                )
            types[barrier.title] = self._to_barrier_type(barrier)

        unknown = self._sentence_scoped_barriers - types.keys()
        if unknown:
            raise ValueError(
                f"Unknown sentence-scoped barrier types: {sorted(unknown)}"
            )
        return types

    def _to_barrier_type(self, barrier: Barrier) -> BarrierType:
        return BarrierType(
            id=barrier.title,
            title=barrier.title,
            category=barrier.category.value,
            description=barrier.description,
            suggestion=barrier.suggested_improvement,
            scope=(
                "sentence"
                if barrier.title in self._sentence_scoped_barriers
                else "tokens"
            ),
        )

    def get_barrier_definitions(self) -> list[BarrierType]:
        """
        Retrieve a static list of all barrier types supported by the
        registered analyzer.
        """
        return [
            barrier_type.model_copy()
            for barrier_type in self._barrier_types.values()
        ]

    def analyze(
        self,
        text: str,
        *,
        check_barriers: bool = True,
        parlance_words: list[ParlanceWord] | None = None,
    ) -> AnalysisResult:
        """
        Analyze a given text for either barriers, parlance words, or both.
        """
        if not check_barriers and parlance_words is None:
            raise ValueError("At least one analysis operation is required")

        analyzed = Text(
            raw=text,
            parser=self._parser,
            analyzer=self._analyzer,
        )

        sentences: list[SentenceResult] = []
        barrier_types: dict[str, BarrierType] = {}

        for sentence in analyzed.sentences:
            tokens = [
                Token(text=token.text, whitespace=_trailing_whitespace(token))
                for token in sentence
            ]

            barriers: list[BarrierOccurrence] | None = None
            if check_barriers:
                barriers = []
                for barrier in sentence.barriers or ():
                    indices = _token_indices(barrier.affected_tokens, tokens)
                    if not indices:
                        continue
                    barrier_type = self._barrier_types.get(
                        barrier.title
                    ) or self._to_barrier_type(barrier)
                    barrier_types[barrier_type.id] = barrier_type
                    barriers.append(
                        BarrierOccurrence(type=barrier_type.id, tokens=indices)
                    )

            parlance: list[int] | None = None
            if parlance_words is not None:
                parlance = _token_indices(
                    (
                        token
                        for word in parlance_words
                        for token in sentence.find(
                            word=word.word,
                            pos=word.pos_tag,
                        )
                        or ()
                    ),
                    tokens,
                )

            sentences.append(
                SentenceResult(
                    tokens=tokens,
                    barriers=barriers,
                    parlance=parlance,
                )
            )

        rebuilt = "".join(
            token.text + token.whitespace
            for sentence in sentences
            for token in sentence.tokens
        )
        if rebuilt != text:
            raise RuntimeError("Tokenization does not reproduce the input text")

        return AnalysisResult(
            sentences=sentences,
            barrier_types=barrier_types,
        )

    def get_operators(self, request: OperatorRequest) -> OperatorResult:
        operators_ = []
        lemmas = []
        occurrences = []
        for token in self._parser(request.input):
            if token.is_punct or token.text.isspace():
                continue
            lemma = token.lemma_.casefold()
            if lemma in self._operators_lemmatized or (
                self.stemmer.stem(lemma) in self._operators_stemmed
                and token.pos_ == "VERB"
            ):
                operators_.append(token.text)
                lemmas.append(lemma)
                occurrences.append(
                    TokenHighlight(
                        token=token.text,
                        start=token._token.idx,
                        end=token._token.idx + len(token.text),
                    )
                )
        return OperatorResult(
            operators=operators_,
            operators_lemmatized=lemmas,
            occurrences=occurrences,
        )

    def get_operator_descriptions(self) -> list[OperatorDescription]:
        return self.operators


def _trailing_whitespace(token: TokenProtocol) -> str:
    """The whitespace directly following the given token."""
    # Acccessing private stuff is dirty but this edge case does not warrant
    # adjusting TokenProtocol.
    return token._token.whitespace_  # pyright: ignore[reportAttributeAccessIssue]


def _token_indices(
    affected: Iterable[TokenProtocol] | None,
    tokens: Sequence[Token],
) -> list[int]:
    """
    Sorted, unique indices of the affected tokens within their sentence.

    Sentences are parsed as separate documents, so `token.i` already is the
    index of a token within its sentence.
    """
    indices: set[int] = set()
    for token in affected or ():
        index = token.i
        if not 0 <= index < len(tokens) or tokens[index].text != token.text:
            raise RuntimeError("Cannot align analyzed token with its sentence")
        indices.add(index)
    return sorted(indices)
