# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
Module for setting up each worker process.
"""

from limes.parsers.lemmatizers import HanTaLemmatizer
from limes.parsers.lemmatizers.hanta.de import STTS_TO_HANTA_GERMAN

from backend.analysis.schemas import (
    AnalysisResult,
    BarrierType,
    OperatorDescription,
    OperatorRequest,
    OperatorResult,
)
from backend.analysis.service import AnalysisService
from backend.parlance.schemas import ParlanceWord

_service: AnalysisService | None = None


def build_service(
    model_name: str,
    operators: list[OperatorDescription],
) -> AnalysisService:
    """Create the analysis service for German texts."""
    import spacy
    from limes.analyzers.de import GermanAnalyzer
    from limes.analyzers.de.barriers import GermanBarrier
    from limes.parsers import SpacyParser

    spacy.require_cpu()  # pyright: ignore[reportPrivateImportUsage]

    return AnalysisService(
        parser=SpacyParser(
            model=model_name,
            lemmatizer=HanTaLemmatizer.from_preset(STTS_TO_HANTA_GERMAN),
        ),
        analyzer=GermanAnalyzer(),
        operators=operators,
        sentence_scoped_barriers={GermanBarrier.LONG_SENTENCE.value.title},
    )


def initialize_worker(
    model_name: str,
    operators: list[OperatorDescription],
):
    """Initialization function for the analysis worker."""
    global _service
    import torch

    torch.set_num_threads(1)

    _service = build_service(model_name, operators)


def get_service() -> AnalysisService:
    if _service is None:
        raise RuntimeError("Analysis worker is not initialized")
    return _service


def analyze_text(
    text: str,
    parlance_words: list[ParlanceWord] | None = None,
    check_barriers: bool = True,
) -> AnalysisResult:
    return get_service().analyze(
        text,
        check_barriers=check_barriers,
        parlance_words=parlance_words,
    )


def get_barrier_definitions() -> list[BarrierType]:
    return get_service().get_barrier_definitions()


def get_operators(request: OperatorRequest) -> OperatorResult:
    return get_service().get_operators(request)
