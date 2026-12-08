# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from fastapi import APIRouter, HTTPException

from backend.analysis.errors import AnalysisBusyError, OperatorsUnavailableError
from backend.analysis.routes import (
    OPERATORS_UNAVAILABLE_DETAIL,
    OPERATORS_UNAVAILABLE_RESPONSE,
    WORKER_POOL_AT_CAPACITY_DETAIL,
    WORKER_POOL_AT_CAPACITY_RESPONSE,
)
from backend.validation.deps import ValidationServiceDep
from backend.validation.schemas import TranslationValidation, ValidationRequest

router = APIRouter(prefix="/validation", tags=["validation"])


@router.post(
    "",
    summary="Validate a translation",
    responses={
        **OPERATORS_UNAVAILABLE_RESPONSE,
        **WORKER_POOL_AT_CAPACITY_RESPONSE,
    },
)
async def post_validation(
    body: ValidationRequest,
    service: ValidationServiceDep,
) -> TranslationValidation:
    """Evaluate the configured metrics and store the validation results."""
    try:
        return await service.run(body)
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
