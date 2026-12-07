# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Entrypoint for the fastAPI application."""

import asyncio
import logging
import multiprocessing
from collections.abc import AsyncGenerator
from concurrent.futures import ProcessPoolExecutor
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from openai import AsyncOpenAI
from pymongo import AsyncMongoClient

from backend.analysis.executor import AnalysisExecutor
from backend.analysis.operators import load_operator_descriptions
from backend.analysis.routes import router as analysis_router
from backend.analysis.worker import initialize_worker
from backend.config import Settings
from backend.feedback.routes import router as feedback_router
from backend.logging import configure_logging
from backend.parlance.routes import router as parlance_router
from backend.telemetry import (
    configure_telemetry,
    instrument_fastapi,
    instrument_mongodb,
)
from backend.translation.client import OpenAICompatibleTranslationClient
from backend.translation.routes import router as translation_router
from backend.translation.service import TranslationService
from backend.validation.routes import router as validation_router

API_PREFIX = "/v1"

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Initialize resources owned by this API worker."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    app.state.settings = settings
    configure_logging(settings.log_level)

    async with AsyncExitStack() as stack:
        if settings.telemetry_enabled:
            stack.enter_context(configure_telemetry(settings))
            instrument_mongodb()
            logger.info(
                "Telemetry enabled; pushing to %s.",
                settings.otel_exporter_otlp_endpoint,
            )
        else:
            logger.info(
                "Telemetry disabled; set OTEL_EXPORTER_OTLP_ENDPOINT to enable."
            )

        # Register mongoDB components.
        mongo_client = AsyncMongoClient(
            settings.mongodb_uri.get_secret_value(),
            serverSelectionTimeoutMS=(
                settings.mongodb_server_selection_timeout_ms
            ),
        )
        stack.push_async_callback(mongo_client.close)
        await mongo_client.admin.command("ping")
        mongodb = mongo_client[settings.mongodb_database]
        app.state.mongodb = mongodb
        app.state.domains = await mongodb["parlance"].distinct("domain")

        # Register `analysis` components.
        operators = load_operator_descriptions()
        pool = ProcessPoolExecutor(
            max_workers=settings.analysis_num_workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=initialize_worker,
            initargs=(settings.analysis_model, operators),
        )
        stack.push_async_callback(
            asyncio.to_thread,
            pool.shutdown,
            wait=True,
            cancel_futures=True,
        )
        executor = await AnalysisExecutor.create(
            pool, operators, max_outstanding=2
        )
        _ = await executor.analyze("Das ist ein kurzer Beispielsatz.")
        app.state.analysis_executor = executor

        # Register `translation` components.
        sdk = await stack.enter_async_context(
            AsyncOpenAI(
                base_url=settings.llm_base_url,
                api_key=settings.llm_api_key.get_secret_value(),
                timeout=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        )
        translation_client = OpenAICompatibleTranslationClient(
            sdk,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
        )
        app.state.translation_service = TranslationService(
            client=translation_client,  # pyright: ignore[reportArgumentType]
            prompt_variant=settings.llm_prompt_variant,
        )

        yield


app = FastAPI(
    lifespan=lifespan,
    # No auto-configure because we baked our own.
    telemetry={"auto_configure": False},
)
instrument_fastapi(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(analysis_router, prefix=API_PREFIX)
app.include_router(feedback_router, prefix=API_PREFIX)
app.include_router(parlance_router, prefix=API_PREFIX)
app.include_router(translation_router, prefix=API_PREFIX)

app.include_router(validation_router, prefix=API_PREFIX)
