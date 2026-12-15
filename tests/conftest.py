# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Shared fixtures for the backend test suite."""

from collections.abc import Callable, Sequence

import pytest
import spacy
from limes.analyzers.base import BaseAnalyzer
from limes.analyzers.de.barriers import GermanBarrier
from limes.models import Barrier, BarrierTemplate
from limes.parsers import SpacyParser
from limes.protocols import DocumentProtocol
from spacy.language import Language
from spacy.tokens import Doc


@Language.component("test_fake_tagger")
def _fake_tagger(doc: Doc) -> Doc:
    """
    Give tokens deterministic lemmas and POS tags so that parlance and
    operator lookups work without loading a real (large) spaCy model:
    capitalized words are nouns, all other words are verbs.
    """
    for token in doc:
        token.lemma_ = token.lower_
        if token.is_punct:
            token.pos_ = "PUNCT"
        elif token.text[:1].isupper():
            token.pos_ = "NOUN"
        else:
            token.pos_ = "VERB"
    return doc


# A detection rule maps a sentence to the tokens forming a barrier, if any.
DetectionRule = Callable[[DocumentProtocol], list | None]


def tokens_with_texts(*texts: str) -> DetectionRule:
    """Rule matching a sentence that contains all given token texts."""

    def rule(sentence: DocumentProtocol) -> list | None:
        matches = []
        for text in texts:
            match = next((t for t in sentence if t.text == text), None)
            if match is None:
                return None
            matches.append(match)
        return matches

    return rule


def all_words_if_longer_than(length: int) -> DetectionRule:
    """Rule mimicking the "long sentence" barrier of the GermanAnalyzer."""

    def rule(sentence: DocumentProtocol) -> list | None:
        words = [t for t in sentence if t.pos_ != "PUNCT"]
        return words if len(words) > length else None

    return rule


class FakeBarrierAnalyzer:
    """Barrier analyzer whose detections are fully controlled by the test."""

    def __init__(
        self,
        rules: Sequence[tuple[BarrierTemplate, DetectionRule]],
        supported: Sequence[BarrierTemplate] | None = None,
    ) -> None:
        self._rules = rules
        self._supported = (
            supported
            if supported is not None
            else [template for template, _ in rules]
        )

    @property
    def supported_barriers(self) -> list[Barrier]:
        return [template.to_barrier() for template in self._supported]

    def __call__(self, sentence: DocumentProtocol) -> list[Barrier]:
        barriers = []
        for template, rule in self._rules:
            tokens = rule(sentence)
            if tokens:
                barriers.append(template.to_barrier(affected_tokens=tokens))
        return barriers


@pytest.fixture(scope="session")
def parser() -> SpacyParser:
    nlp = spacy.blank("de")
    nlp.add_pipe("test_fake_tagger")
    nlp.add_pipe("sentencizer")
    return SpacyParser(model=nlp)


@pytest.fixture
def make_analyzer() -> Callable[..., BaseAnalyzer]:
    def factory(
        rules: Sequence[tuple[BarrierTemplate, DetectionRule]] = (),
        supported: Sequence[BarrierTemplate] | None = None,
    ) -> BaseAnalyzer:
        return BaseAnalyzer(
            barrier_analyzer=FakeBarrierAnalyzer(rules, supported),  # pyright: ignore[reportArgumentType]
            complexity_analyzer=None,  # pyright: ignore[reportArgumentType]
        )

    return factory


PASSIVE = GermanBarrier.PASSIVE_VOICE.value
LONG_SENTENCE = GermanBarrier.LONG_SENTENCE.value
DECOMPOSED_VERB = GermanBarrier.DECOMPOSED_VERB.value
