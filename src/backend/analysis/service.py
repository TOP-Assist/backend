# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Service class for text analysis functionality."""

from collections.abc import Iterable, Sequence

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
    operators : list[OperatorDescription]
        The operators to find in texts.
    """

    stemmer = Cistem()

    def __init__(
        self,
        parser: SpacyParser,
        analyzer: BaseAnalyzer,
        operators: list[OperatorDescription],
    ) -> None:
        self._parser = parser
        self._analyzer = analyzer
        self._barrier_types = self._build_barrier_types(
            analyzer.supported_barriers
        )

        self._operators_lemmatized = [
            token.lemma_.casefold()
            for doc in self._parser._nlp.pipe(op.operator for op in operators)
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
            types[barrier.title] = BarrierType.from_limes_barrier(barrier)
        return types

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
                    ) or BarrierType.from_limes_barrier(barrier)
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
