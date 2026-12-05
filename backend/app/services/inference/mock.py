"""Development-only simulated engine (ADR 0005, moved to the backend in ADR 0006).

Walks through the real job states with realistic pacing and returns the input with a color shift
and a visible "Resultado simulado" mark, so its output can never pass for a real edit.

Prompt keywords to exercise error handling:
- `#fallo`   → fails mid-run with an `inference` error
- `#memoria` → fails while loading the model with an `out_of_memory` error
"""

import asyncio
import io

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from app.domain.jobs import ErrorKind
from app.services.inference.base import (
    CancelCheck,
    Cancelled,
    EditRequest,
    EditResult,
    ProgressReporter,
    ProviderError,
)

FAIL_KEYWORD = "#fallo"
OUT_OF_MEMORY_KEYWORD = "#memoria"

LOAD_SECONDS = 0.8
RUN_BUDGET_SECONDS = 2.0


def render_mock(image: bytes, seed: int) -> tuple[bytes, int, int]:
    """CPU-bound; run in a thread."""
    with Image.open(io.BytesIO(image)) as source:
        rgb = ImageOps.exif_transpose(source).convert("RGB")
    r, g, b = rgb.split()
    channels = [(r, g, b), (g, b, r), (b, r, g)][seed % 3]
    result = ImageEnhance.Color(Image.merge("RGB", channels)).enhance(1.25)

    draw = ImageDraw.Draw(result, "RGBA")
    size = max(14, result.width // 40)
    font = ImageFont.load_default(size=size)
    label = "Resultado simulado"
    pad = size // 2
    left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
    box_h = bottom - top + pad * 2
    draw.rectangle(
        (0, result.height - box_h, right - left + pad * 2, result.height), fill=(0, 0, 0, 140)
    )
    draw.text((pad - left, result.height - box_h + pad - top), label, font=font, fill="white")

    buffer = io.BytesIO()
    result.save(buffer, format="PNG")
    return buffer.getvalue(), result.width, result.height


class MockProvider:
    id = "mock"
    name = "Motor simulado"
    simulated = True

    def __init__(self, delay_scale: float = 1.0) -> None:
        self.delay_scale = delay_scale

    async def release(self) -> None:
        """Nothing to free: the mock engine keeps no state."""

    async def _sleep(self, seconds: float, is_cancelled: CancelCheck) -> None:
        await asyncio.sleep(seconds * self.delay_scale)
        if is_cancelled():
            raise Cancelled

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        await progress.loading_model()
        await self._sleep(LOAD_SECONDS, is_cancelled)
        if OUT_OF_MEMORY_KEYWORD in request.prompt:
            raise ProviderError(
                ErrorKind.OUT_OF_MEMORY, "No hay memoria suficiente para cargar el modelo."
            )

        total = request.parameters.steps
        for step in range(1, total + 1):
            await progress.step(step, total)
            await self._sleep(RUN_BUDGET_SECONDS / total, is_cancelled)
            if step == (total + 1) // 2 and FAIL_KEYWORD in request.prompt:
                raise ProviderError(ErrorKind.INFERENCE, "El motor falló a mitad de la edición.")

        png, width, height = await asyncio.to_thread(render_mock, request.image, request.seed)
        return EditResult(image_png=png, width=width, height=height)
