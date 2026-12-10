# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""HTTP route definitions for text analysis functionality."""

from fastapi import APIRouter, HTTPException

from backend.analysis.deps import AnalysisExecutorDep
from backend.analysis.errors import AnalysisBusyError, OperatorsUnavailableError
from backend.analysis.schemas import (
    AnalysisRequest,
    AnalysisResult,
    BarrierDescription,
    OperatorDescription,
    OperatorRequest,
    OperatorResult,
)

router = APIRouter(prefix="/analysis", tags=["analysis"])

OPERATORS_UNAVAILABLE_DETAIL = "No operators are installed on this server."
OPERATORS_UNAVAILABLE_RESPONSE = {
    501: {"description": OPERATORS_UNAVAILABLE_DETAIL}
}

WORKER_POOL_AT_CAPACITY_DETAIL = "Analysis workers are currently at capacity."
WORKER_POOL_AT_CAPACITY_RESPONSE = {
    503: {"description": WORKER_POOL_AT_CAPACITY_DETAIL}
}


@router.post(
    "",
    responses=WORKER_POOL_AT_CAPACITY_RESPONSE,
)
async def post_analysis(
    executor: AnalysisExecutorDep,
    body: AnalysisRequest,
) -> AnalysisResult:
    try:
        return await executor.analyze(
            body.text,
            body.parlance_words,
            body.check_barriers,
        )
    except AnalysisBusyError as exc:
        raise HTTPException(
            status_code=503,
            detail=WORKER_POOL_AT_CAPACITY_DETAIL,
        ) from exc


@router.get("/barriers")
def get_barrier_definitions(
    executor: AnalysisExecutorDep,
) -> list[BarrierDescription]:
    return executor.get_barrier_definitions()


@router.post(
    "/operators",
    responses={
        **OPERATORS_UNAVAILABLE_RESPONSE,
        **WORKER_POOL_AT_CAPACITY_RESPONSE,
    },
)
async def get_operators(
    executor: AnalysisExecutorDep, body: OperatorRequest
) -> OperatorResult:
    try:
        return await executor.get_operators(body)
    except OperatorsUnavailableError as exc:
        raise HTTPException(
            status_code=501,
            detail=OPERATORS_UNAVAILABLE_DETAIL,
        ) from exc
    except AnalysisBusyError as exc:
        raise HTTPException(
            status_code=503,
            detail=WORKER_POOL_AT_CAPACITY_DETAIL,
        ) from exc


@router.get("/operators", responses=OPERATORS_UNAVAILABLE_RESPONSE)
async def get_operator_definitions(
    executor: AnalysisExecutorDep,
) -> list[OperatorDescription]:
    try:
        return executor.get_operator_descriptions()
    except OperatorsUnavailableError as exc:
        raise HTTPException(
            status_code=501,
            detail=OPERATORS_UNAVAILABLE_DETAIL,
        ) from exc
