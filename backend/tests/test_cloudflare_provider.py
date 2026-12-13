"""Cloudflare Workers AI provider (B-32, ADR 0015) with a fake HTTP transport."""

import asyncio
import base64
import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import AppError
from app.domain.jobs import ErrorKind, GenerationParameters
from app.domain.models import RuntimeStatus
from app.services.inference.base import Cancelled, EditRequest, LoraSpec, ProviderError
from app.services.inference.cloudflare import CloudflareProvider, output_size
from app.services.inference.registry import ProviderRegistry
from app.services.models.registry import get_model_definition, get_model_runtime
from tests.fake_mflux import RecordingProgress
from tests.images import image_bytes


def settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": "test",
        "storage_dir": tmp_path / "storage",
        "cloudflare_provider_enabled": True,
        "cloudflare_account_id": "account123",
        "cloudflare_api_token": SecretStr("token456"),
        **_disabled_local_engines(),
        **overrides,
    }
    return Settings(_env_file=None, **values)


def _disabled_local_engines() -> dict[str, bool]:
    return {
        "klein_provider_enabled": False,
        "flux3_provider_enabled": False,
        "klein_base_provider_enabled": False,
        "qwen_angles_provider_enabled": False,
    }


def request() -> EditRequest:
    return EditRequest(
        image=image_bytes("PNG", (1024, 512)),
        prompt="cambia el fondo a un atardecer",
        parameters=GenerationParameters(seed=7, steps=4, guidance=1.0),
        seed=7,
    )


def jpeg_base64(size: tuple[int, int] = (64, 64)) -> str:
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 80, 40)).save(buffer, format="JPEG")
    return base64.b64encode(buffer.getvalue()).decode()


def transport(
    status: int = 200,
    payload: dict[str, Any] | None = None,
    seen: dict[str, Any] | None = None,
) -> httpx.MockTransport:
    body = payload or {"success": True, "result": {"image": jpeg_base64()}}

    def handler(incoming: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen["url"] = str(incoming.url)
            seen["auth"] = incoming.headers.get("authorization")
            seen["body"] = incoming.read()
        if status != 200:
            return httpx.Response(status, json=payload or {"success": False, "errors": []})
        return httpx.Response(200, json=body)

    return httpx.MockTransport(handler)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# --------------------------------------------------------------- contract


def test_is_installed_needs_the_opt_in_and_both_credentials(tmp_path: Path) -> None:
    assert CloudflareProvider(settings(tmp_path)).is_installed is True
    assert (
        CloudflareProvider(settings(tmp_path, cloudflare_provider_enabled=False)).is_installed
        is False
    )
    assert CloudflareProvider(settings(tmp_path, cloudflare_account_id="")).is_installed is False
    assert (
        CloudflareProvider(settings(tmp_path, cloudflare_api_token=SecretStr(""))).is_installed
        is False
    )


def test_unprefixed_cloudflare_variables_are_accepted(tmp_path: Path) -> None:
    env_file = tmp_path / "local.env"
    env_file.write_text("CLOUDFLARE_ACCOUNT_ID=acc\nCLOUDFLARE_API_TOKEN=tok\n", encoding="utf-8")

    configured = Settings(_env_file=env_file)

    assert configured.cloudflare_configured is True
    assert configured.cloudflare_account_id == "acc"
    assert configured.cloudflare_api_token.get_secret_value() == "tok"


def test_sends_the_documented_multipart_request(tmp_path: Path) -> None:
    seen: dict[str, Any] = {}
    provider = CloudflareProvider(settings(tmp_path), transport=transport(seen=seen))

    result = run(provider.edit(request(), RecordingProgress(), lambda: False))

    assert seen["url"] == (
        "https://api.cloudflare.com/client/v4/accounts/account123/ai/run/"
        "@cf/black-forest-labs/flux-2-klein-4b"
    )
    assert seen["auth"] == "Bearer token456"
    body: bytes = seen["body"]
    for field in (
        b'name="prompt"',
        b'name="width"\r\n\r\n1024\r\n',
        b'name="height"\r\n\r\n512\r\n',
        b'name="seed"\r\n\r\n7\r\n',
        b'name="guidance"\r\n\r\n1.0\r\n',
        b'name="input_image_0"',
        b'filename="referencia.png"',
    ):
        assert field in body, field
    with Image.open(io.BytesIO(result.image_png)) as image:
        assert image.size == (64, 64)


def test_reference_is_shrunk_below_512_and_output_keeps_the_working_size(
    tmp_path: Path,
) -> None:
    provider = CloudflareProvider(settings(tmp_path))

    reference, width, height = provider._prepare(image_bytes("PNG", (1024, 512)))

    with Image.open(io.BytesIO(reference)) as image:
        assert max(image.size) <= 511
    assert (width, height) == (1024, 512)


def test_output_size_respects_cloudflare_limits() -> None:
    assert output_size(1024, 512, 1920) == (1024, 512)
    assert output_size(4000, 100, 1920) == (1920, 256)
    assert output_size(64, 64, 1920) == (256, 256)


def test_rejects_non_fixed_parameters_before_calling_the_api(tmp_path: Path) -> None:
    provider = CloudflareProvider(settings(tmp_path), transport=transport())

    for parameters in (
        GenerationParameters(seed=7, steps=8, guidance=1.0),
        GenerationParameters(seed=7, steps=4, guidance=3.5),
    ):
        with pytest.raises(ProviderError) as error:
            run(
                provider.edit(
                    EditRequest(
                        image=image_bytes(),
                        prompt="x",
                        parameters=parameters,
                        seed=7,
                    ),
                    RecordingProgress(),
                    lambda: False,
                )
            )
        assert error.value.kind is ErrorKind.INVALID_INPUT


def test_rejects_lora_adapters(tmp_path: Path) -> None:
    provider = CloudflareProvider(settings(tmp_path), transport=transport())

    with pytest.raises(ProviderError) as error:
        run(
            provider.edit(
                EditRequest(
                    image=image_bytes(),
                    prompt="x",
                    parameters=GenerationParameters(seed=7, steps=4, guidance=1.0),
                    seed=7,
                    lora=LoraSpec(path=tmp_path / "adapter.safetensors", scale=1.0),
                ),
                RecordingProgress(),
                lambda: False,
            )
        )

    assert error.value.kind is ErrorKind.INVALID_INPUT


def test_not_configured_is_not_installed(tmp_path: Path) -> None:
    provider = CloudflareProvider(
        settings(tmp_path, cloudflare_provider_enabled=False), transport=transport()
    )

    with pytest.raises(ProviderError) as error:
        run(provider.edit(request(), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.NOT_INSTALLED


def test_initial_cancel_does_not_call_the_api(tmp_path: Path) -> None:
    called = False

    def handler(_: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        nonlocal called
        called = True
        return httpx.Response(200, json={"success": True, "result": {"image": jpeg_base64()}})

    provider = CloudflareProvider(settings(tmp_path), transport=httpx.MockTransport(handler))

    with pytest.raises(Cancelled):
        run(provider.edit(request(), RecordingProgress(), lambda: True))

    assert called is False


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, ErrorKind.AUTH),
        (403, ErrorKind.AUTH),
        (429, ErrorKind.QUOTA),
        (400, ErrorKind.INVALID_INPUT),
        (500, ErrorKind.INFERENCE),
    ],
)
def test_http_failures_are_normalized(tmp_path: Path, status: int, kind: ErrorKind) -> None:
    provider = CloudflareProvider(settings(tmp_path), transport=transport(status=status))

    with pytest.raises(ProviderError) as error:
        run(provider.edit(request(), RecordingProgress(), lambda: False))

    assert error.value.kind is kind


def test_content_moderation_is_a_distinct_error(tmp_path: Path) -> None:
    payload = {
        "success": False,
        "errors": [{"message": "AiError: Your output has been flagged. Choose another image."}],
    }
    provider = CloudflareProvider(
        settings(tmp_path), transport=transport(status=400, payload=payload)
    )

    with pytest.raises(ProviderError) as error:
        run(provider.edit(request(), RecordingProgress(), lambda: False))

    assert error.value.kind is ErrorKind.CONTENT
    assert "contenido" in error.value.message


# ------------------------------------------------------- registry/catalog


def test_registry_reaches_the_cloud_only_explicitly(tmp_path: Path) -> None:
    registry = ProviderRegistry(settings(tmp_path, enable_mock_provider=False))

    assert registry.resolve("cloud") is registry.cloudflare
    assert "flux2-klein-4b-cloudflare" in registry.installed_model_ids
    with pytest.raises(AppError) as error:
        registry.resolve("auto")
    assert error.value.kind is ErrorKind.NOT_INSTALLED


def test_catalog_describes_the_cloud_engine() -> None:
    definition = get_model_definition("flux2-klein-4b-cloudflare")

    assert definition is not None
    assert definition.cloud is True
    assert definition.engine_spec is not None
    assert [p.default for p in definition.engine_spec.parameters] == [4, 1.0]
    available = get_model_runtime(
        "flux2-klein-4b-cloudflare", frozenset({"flux2-klein-4b-cloudflare"})
    )
    assert available.status is RuntimeStatus.AVAILABLE
    assert available.detail is not None and "Cloudflare" in available.detail
    missing = get_model_runtime("flux2-klein-4b-cloudflare")
    assert missing.status is RuntimeStatus.NOT_INSTALLED
    assert missing.detail is not None and "Cloudflare" in missing.detail
