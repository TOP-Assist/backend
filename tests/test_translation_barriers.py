# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Tests for how barriers are passed to and formatted for the LLM."""

import pytest
from pydantic import ValidationError

from backend.analysis.schemas import BarrierType
from backend.translation.schemas import TranslationBarrier, TranslationRequest
from backend.translation.strategies import default

PASSIVE = BarrierType(
    id="Passivstruktur",
    title="Passivstruktur",
    category="Komplexe Verb-Konstruktion",
    description="…",
    suggestion="Handelnde Person einfügen oder zumindest ein 'man'.",
    scope="tokens",
)
NUMERAL = BarrierType(
    id="Zahlwort",
    title="Zahlwort",
    category="Wortwahl",
    description="…",
    suggestion="Zahlen als Ziffern schreiben.",
    scope="tokens",
)
LONG_SENTENCE = BarrierType(
    id="Langer Satz",
    title="Langer Satz",
    category="Satzbau",
    description="…",
    suggestion="Kürzere Sätze.",
    scope="sentence",
)
TYPES = {t.id: t for t in (PASSIVE, NUMERAL, LONG_SENTENCE)}
PROMPT = "Barrieren: {barriers}\nFachwörter: {parlance_words}"


def barriers_section(*barriers: TranslationBarrier) -> str:
    prompt = default.prepare(PROMPT, barriers=barriers, barrier_types=TYPES)
    return prompt.split("\n")[0].removeprefix("Barrieren: ")


def test_occurrences_are_grouped_by_type_in_order_of_appearance():
    # Arrange
    barriers = [
        TranslationBarrier(
            type="Passivstruktur", fragments=["werde", "gerufen"]
        ),
        TranslationBarrier(type="Zahlwort", fragments=["drei"]),
        TranslationBarrier(
            type="Passivstruktur", fragments=["wurde", "gesehen"]
        ),
    ]

    # Act
    prompt = default.prepare(PROMPT, barriers=barriers, barrier_types=TYPES)

    # Assert
    assert prompt.splitlines()[:2] == [
        (
            "Barrieren: 1. Passivstruktur: „werde … gerufen“, „wurde … gesehen“. "
            "Diese Sprachbarriere kann wie folgt entfernt werden: "
            "Handelnde Person einfügen oder zumindest ein 'man'."
        ),
        (
            "2. Zahlwort: „drei“. Diese Sprachbarriere kann wie folgt entfernt "
            "werden: Zahlen als Ziffern schreiben."
        ),
    ]


def test_sentence_scoped_barriers_are_not_listed():
    # Arrange
    barrier = TranslationBarrier(
        type="Langer Satz", fragments=["Ein", "langer Satz"]
    )

    # Act
    section = barriers_section(barrier)

    # Assert
    assert section == "Keine Sprachbarrieren identifiziert."


def test_unknown_barrier_types_are_skipped():
    # Arrange
    barriers = [
        TranslationBarrier(type="Gibt es nicht", fragments=["x"]),
        TranslationBarrier(type="Zahlwort", fragments=["drei"]),
    ]

    # Act
    section = barriers_section(*barriers)

    # Assert
    assert section.startswith("1. Zahlwort: „drei“.")


def test_no_barriers():
    # Act
    section = barriers_section()

    # Assert
    assert section == "Keine Sprachbarrieren identifiziert."


def test_request_requires_at_least_one_fragment_per_barrier():
    # Arrange
    barriers = [{"type": "Zahlwort", "fragments": []}]

    # Act & Assert
    with pytest.raises(ValidationError):
        TranslationRequest(text="Text", barriers=barriers)  # pyright: ignore[reportArgumentType]
