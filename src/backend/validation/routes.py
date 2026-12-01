# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from fastapi import APIRouter, HTTPException

from backend.analysis.errors import AnalysisBusyError
from backend.validation.deps import ValidationServiceDep
from backend.validation.schemas import TranslationValidation, ValidationRequest

router = APIRouter(prefix="/validation", tags=["validation"])


@router.post(
    "",
    summary="Validate a translation",
    responses={
        503: {"description": "Analysis workers are currently at capacity."}
    },
)
async def post_validation(
    body: ValidationRequest,
    service: ValidationServiceDep,
) -> TranslationValidation:
    """Evaluate the configured metrics and store the validation results."""
    try:
        return await service.run(body)
    except AnalysisBusyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Analysis is currently at capacity. Please retry.",
        ) from exc
