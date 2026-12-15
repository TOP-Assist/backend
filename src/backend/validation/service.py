# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import logging
from collections.abc import Callable
from importlib.resources import files
from typing import ClassVar, TypeVar

from pymongo.asynchronous.collection import AsyncCollection

from backend.analysis.executor import AnalysisExecutor
from backend.analysis.schemas import AnalysisResult
from backend.validation.schemas import TranslationValidation, ValidationRequest
from backend.validation.validators.base import Validator

logger = logging.getLogger(__name__)

ValidatorType = TypeVar("ValidatorType", bound=type[Validator])


class ValidationService:
    """
    Service for validating a translation after it was generated.

    Each validator is registered to `self._registry` using the register decorator
    and a unique identifier ("name") before initialization. For the registry to
    work, the validator must be included in validators/__init__.py

    Upon initialization of the service, parametrized validators are initialized
    from resources/validator_config.json.
    """

    _registry: ClassVar[dict[str, ValidatorType]] = {}

    @classmethod
    def register(cls) -> Callable[[ValidatorType], ValidatorType]:
        """Registry decorator, used to decorate validator metrics to include them in validation."""

        def decorator(validator_cls: ValidatorType) -> ValidatorType:
            name = validator_cls.__name__
            if not issubclass(validator_cls, Validator):
                logger.error(
                    f"Validator {name} must be a subclass of Validator"
                )

            cls._registry[name] = validator_cls
            return validator_cls

        return decorator

    def __init__(
        self, collection: AsyncCollection, analysis_executor: AnalysisExecutor
    ):
        self._collection = collection
        self._analysis_executor = analysis_executor

        config = (
            files("backend.validation") / "resources" / "validator_config.json"
        )
        with config.open(encoding="utf-8") as f:
            validator_config = json.load(f)

        self.validators = {}
        for k, v in validator_config.items():
            validator_id = v.pop("validator_id")
            if validator_id not in self._registry:
                logger.error(f"Validator {validator_id} not found in registry.")
                continue
            validator_cls = self._registry[validator_id]
            self.validators[k] = validator_cls(
                validator_cls._parametrization(**v)
            )

    async def run(self, request: ValidationRequest) -> TranslationValidation:
        # One after the other, so that a validation never occupies more than
        # one analysis worker.
        input = await self._analyze(request.input_text)
        output = await self._analyze(request.output_text)

        results = {
            validator_name: await validator.run(input, output)
            for validator_name, validator in self.validators.items()
        }

        validation_result = TranslationValidation(
            input=input, output=output, results=results
        )

        # The texts themselves are not stored.
        result = await self._collection.insert_one(
            validation_result.model_dump(exclude={"input", "output"})
        )

        validation_result.inserted_id = str(result.inserted_id)
        return validation_result

    async def _analyze(self, text: str) -> AnalysisResult:
        """Analyze a text for everything that validators look at."""
        return await self._analysis_executor.analyze(
            text, check_barriers=False, check_operators=True
        )
