# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
End-to-end tests against the production spaCy model and the GermanAnalyzer.

Loading the transformer model takes a while, so these tests only run when
requested explicitly: `uv run --group test pytest -m integration`.
"""

import pytest

from backend.analysis.operators import load_operator_descriptions
from backend.analysis.service import AnalysisService
from backend.analysis.worker import build_service

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def service() -> AnalysisService:
    try:
        return build_service("de_dep_news_trf", load_operator_descriptions())
    except (OSError, ValueError) as exc:  # pragma: no cover
        pytest.skip(f"Production model unavailable: {exc}")


def test_real_pipeline_produces_lossless_tokens(service):
    # Arrange
    text = "  Führende Leerzeichen.\n\nEin neuer Absatz mit Emoji 😀 am Ende."

    # Act
    result = service.analyze(text)

    # Assert
    rebuilt = "".join(
        token.text + token.whitespace
        for sentence in result.sentences
        for token in sentence.tokens
    )
    assert rebuilt == text


def test_real_pipeline_connects_passive_voice_tokens(service):
    # Arrange
    text = "Ich werde zum Essen nach unten gerufen."

    # Act
    result = service.analyze(text)

    # Assert
    passive = [
        (sentence, barrier)
        for sentence in result.sentences
        for barrier in sentence.barriers or []
        if barrier.type == "Passivstruktur"
    ]
    assert len(passive) == 1
    sentence, barrier = passive[0]
    assert [sentence.tokens[i].text for i in barrier.tokens] == [
        "werde",
        "gerufen",
    ]


def test_real_pipeline_marks_long_sentence_as_sentence_scoped(service):
    # Arrange
    text = (
        "Die Schülerinnen und Schüler sollen in einem ausführlichen Text "
        "erläutern, welche Auswirkungen die Maßnahmen auf die Umwelt haben."
    )

    # Act
    result = service.analyze(text)

    # Assert
    assert result.barrier_types["Langer Satz"].scope == "sentence"


def test_real_pipeline_finds_operators_per_sentence(service):
    # Arrange
    text = "Ich werde gerufen. Bitte erläutern Sie den Versuch."

    # Act
    result = service.analyze(text, check_barriers=False, check_operators=True)

    # Assert
    found = [
        (index, sentence.tokens[occurrence.tokens[0]].text, occurrence.operator)
        for index, sentence in enumerate(result.sentences)
        for occurrence in sentence.operators or []
    ]
    assert found == [(1, "erläutern", "erläutern")]
    assert result.operator_definitions["erläutern"].definition
