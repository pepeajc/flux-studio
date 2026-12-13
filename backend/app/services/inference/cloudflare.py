"""Cloud editing on Cloudflare Workers AI: FLUX.2 [klein] 4B (B-32, ADR 0015).

The same distilled model as the local FAST engine, run by Cloudflare. It is **opt-in** and only
reached with `model_preference=cloud`: Auto never sends an image off the machine. The API
contract (changelog 2026-01-15) is a multipart POST with `prompt`, `width`, `height`, `seed`,
`guidance` and up to four `input_image_N` references, each smaller than 512x512; the response
carries a base64 JPEG in `result.image`.

The reference cap reuses the working-copy helper (ADR 0014): the app's chosen working size still
decides the output size, and only the reference is shrunk to Cloudflare's limit. Failures are
normalized to the existing `ErrorKind`s plus `auth` (bad/missing token) and `quota` (daily
neurons or rate limit).
"""

import asyncio
import base64
import contextlib
import io
import logging
import time
from typing import Any

import httpx
from PIL import Image

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import (
    CancelCheck,
    Cancelled,
    EditRequest,
    EditResult,
    ProgressReporter,
    ProviderError,
)
from app.services.inference.mflux_engine import fit_output_size
from app.services.storage.images import resize_for_work

logger = logging.getLogger(__name__)

MODEL_ID = "flux2-klein-4b-cloudflare"
MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
STEPS = 4  # fixed by the distilled checkpoint (Cloudflare ignores `steps`)
GUIDANCE = 1.0
MIN_OUTPUT_SIDE = 256
MAX_ATTEMPTS = 2
RETRY_DELAYS = (0.5, 1.0)
POLL_SECONDS = 0.5

ACCOUNT_URL = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"


def output_size(width: int, height: int, max_side: int) -> tuple[int, int]:
    """Cloudflare output: 256-1920 px, multiples of 16, capped by the engine megapixels."""
    width, height = fit_output_size(width, height, max_side * max_side)
    return (
        max(MIN_OUTPUT_SIDE, min(max_side, width)),
        max(MIN_OUTPUT_SIDE, min(max_side, height)),
    )


class CloudflareProvider:
    id = MODEL_ID
    name = "FLUX.2 Klein 4B (nube)"
    simulated = False

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    @property
    def enabled(self) -> bool:
        return self._settings.cloudflare_provider_enabled

    @property
    def is_installed(self) -> bool:
        return self._settings.cloudflare_configured and self._settings.cloudflare_model == MODEL

    async def release(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            await client.aclose()

    # ------------------------------------------------------------------ edit

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        if is_cancelled():
            raise Cancelled
        if not self.is_installed:
            raise ProviderError(
                ErrorKind.NOT_INSTALLED,
                "El motor en la nube no está configurado: faltan las credenciales de Cloudflare.",
            )
        self._validate_parameters(request.parameters)
        if request.lora is not None:
            raise ProviderError(
                ErrorKind.INVALID_INPUT, "El motor en la nube no admite adaptadores LoRA."
            )

        await progress.running()
        try:
            reference, width, height = await asyncio.to_thread(self._prepare, request.image)
            payload = await self._post_with_cancellation(
                request, reference, width, height, is_cancelled
            )
            return await asyncio.to_thread(self._decode, payload)
        except ProviderError:
            raise
        except Cancelled:
            raise
        except Exception as error:
            logger.exception("Cloudflare edit failed")
            raise ProviderError(
                ErrorKind.INFERENCE, "El motor en la nube falló inesperadamente."
            ) from error

    def _validate_parameters(self, parameters: GenerationParameters) -> None:
        if parameters.steps != STEPS:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"El motor de la nube edita con {STEPS} pasos fijos.",
            )
        if abs(parameters.guidance - GUIDANCE) > 1e-6:
            raise ProviderError(
                ErrorKind.INVALID_INPUT,
                f"El motor de la nube edita con fidelidad {GUIDANCE:.1f}.",
            )

    def _prepare(self, data: bytes) -> tuple[bytes, int, int]:
        """Reference below 512x512 (reusing the working-copy helper) and the output size."""
        with Image.open(io.BytesIO(data)) as source:
            width, height = output_size(
                source.width, source.height, self._settings.cloudflare_max_output_side
            )
        reference, _, _ = resize_for_work(data, self._settings.cloudflare_max_reference_side)
        return reference, width, height

    async def _post_with_cancellation(
        self,
        request: EditRequest,
        reference: bytes,
        width: int,
        height: int,
        is_cancelled: CancelCheck,
    ) -> str:
        task = asyncio.create_task(self._post(request, reference, width, height))
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=POLL_SECONDS)
                if done:
                    return task.result()
                if is_cancelled():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
                    raise Cancelled
        finally:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    async def _post(self, request: EditRequest, reference: bytes, width: int, height: int) -> str:
        client = await self._get_client()
        url = ACCOUNT_URL.format(
            account_id=self._settings.cloudflare_account_id,
            model=self._settings.cloudflare_model,
        )
        headers = {
            "Authorization": (f"Bearer {self._settings.cloudflare_api_token.get_secret_value()}"),
            "Accept": "application/json",
        }
        data = {
            "prompt": request.prompt,
            "width": str(width),
            "height": str(height),
            "seed": str(request.seed),
            "guidance": str(GUIDANCE),
        }
        files = {"input_image_0": ("referencia.png", reference, "image/png")}

        for attempt in range(MAX_ATTEMPTS):
            started = time.perf_counter()
            try:
                response = await client.post(url, headers=headers, data=data, files=files)
            except (httpx.TimeoutException, httpx.RequestError) as error:
                if attempt + 1 < MAX_ATTEMPTS:
                    await asyncio.sleep(RETRY_DELAYS[attempt])
                    continue
                raise ProviderError(
                    ErrorKind.INFERENCE,
                    "No se pudo contactar con Cloudflare; revisa la conexión.",
                ) from error

            if response.status_code >= 500 and attempt + 1 < MAX_ATTEMPTS:
                await asyncio.sleep(RETRY_DELAYS[attempt])
                continue

            self._raise_for_status(response)
            payload = self._parse(response)
            logger.info(
                "Cloudflare edit done in %.2fs (%s)", time.perf_counter() - started, MODEL_ID
            )
            return payload
        raise AssertionError("unreachable")  # pragma: no cover

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status in (401, 403):
            raise ProviderError(
                ErrorKind.AUTH,
                "Cloudflare rechazó las credenciales; revisa el token de la API.",
            )
        if status == 429:
            raise ProviderError(
                ErrorKind.QUOTA,
                "La cuota o el límite de peticiones de Cloudflare se ha agotado; la cuota "
                "gratuita se reinicia a las 00:00 UTC.",
            )
        if status >= 500:
            raise ProviderError(ErrorKind.INFERENCE, "Cloudflare falló al procesar la edición.")
        if status >= 400:
            detail = self._error_detail(response)
            if "flagged" in detail.lower() or "content" in detail.lower():
                raise ProviderError(
                    ErrorKind.CONTENT,
                    "Cloudflare bloqueó la imagen por sus filtros de contenido; prueba otra foto "
                    "o instrucción.",
                )
            message = "Cloudflare rechazó la petición; revisa la imagen y los parámetros."
            if detail:
                message = f"Cloudflare rechazó la petición: {detail}"
            raise ProviderError(ErrorKind.INVALID_INPUT, message)

    def _error_detail(self, response: httpx.Response) -> str:
        """First Cloudflare error message, safe to show (it never includes the prompt or image)."""
        try:
            payload: Any = response.json()
        except ValueError:
            return ""
        if not isinstance(payload, dict):
            return ""
        errors = payload.get("errors")
        if isinstance(errors, list) and errors and isinstance(errors[0], dict):
            message = errors[0].get("message")
            if isinstance(message, str):
                return message[:300]
        return ""

    def _parse(self, response: httpx.Response) -> str:
        try:
            payload: Any = response.json()
        except ValueError as error:
            raise ProviderError(
                ErrorKind.INFERENCE, "Cloudflare devolvió una respuesta ilegible."
            ) from error
        if not isinstance(payload, dict):
            raise ProviderError(
                ErrorKind.INFERENCE, "Cloudflare devolvió una respuesta inesperada."
            )
        if payload.get("success") is False:
            raise ProviderError(ErrorKind.INFERENCE, "Cloudflare informó de un error al editar.")
        result = payload.get("result")
        image = result.get("image") if isinstance(result, dict) else None
        if not isinstance(image, str):
            raise ProviderError(ErrorKind.INFERENCE, "Cloudflare no devolvió ninguna imagen.")
        return image

    def _decode(self, image_b64: str) -> EditResult:
        try:
            raw = base64.b64decode(image_b64, validate=True)
        except ValueError as error:
            raise ProviderError(
                ErrorKind.INFERENCE, "Cloudflare devolvió una imagen corrupta."
            ) from error
        with Image.open(io.BytesIO(raw)) as image:
            png = io.BytesIO()
            image.convert("RGB").save(png, format="PNG")
            return EditResult(image_png=png.getvalue(), width=image.width, height=image.height)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self._settings.cloudflare_timeout_seconds,
                transport=self._transport,
            )
        return self._client
