"""Fake mflux for provider tests: no real ML, no real weights.

The providers import mflux lazily inside the worker thread, so the tests inject these fake
modules into `sys.modules`. They exercise our orchestration (lazy load, progress,
cancellation, error normalization, release), not the models; the real engines were validated
by the M4 benchmarks (docs/research/benchmarks/).
"""

import asyncio
import sys
import threading
import types
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

import pytest
from PIL import Image


@dataclass
class FakeCallbacks:
    """Mirror of mflux's CallbackRegistry dispatch surface used by the provider."""

    in_loop: list[Any]
    before_loop: list[Any]

    def register(self, callback: Any) -> None:
        if hasattr(callback, "call_in_loop"):
            self.in_loop.append(callback)
        if hasattr(callback, "call_before_loop"):
            self.before_loop.append(callback)


class FakeGeneratedImage:
    def __init__(self, image: Image.Image) -> None:
        self.image = image


class FakeFlux2KleinEdit:
    """Stands in for mflux's edit variant: records init args, runs the callback hooks."""

    instances: ClassVar[list["FakeFlux2KleinEdit"]] = []
    fail_with: ClassVar[Exception | None] = None

    def __init__(
        self,
        quantize: int | None = None,
        model_path: str | None = None,
        model_config: object = None,
        small_text_encoder: bool = False,
        lora_paths: list[str] | None = None,
        lora_scales: list[float] | None = None,
    ) -> None:
        self.quantize = quantize
        self.model_path = model_path
        self.model_config = model_config
        self.small_text_encoder = small_text_encoder
        self.lora_paths = lora_paths
        self.lora_scales = lora_scales
        self.callbacks = FakeCallbacks(in_loop=[], before_loop=[])
        self.last_call: dict[str, Any] = {}
        # MLX streams are per thread: the provider must load and run on the same one.
        self.threads: set[int] = {threading.get_ident()}
        FakeFlux2KleinEdit.instances.append(self)

    def generate_image(
        self,
        seed: int,
        prompt: str,
        num_inference_steps: int = 4,
        height: int = 1024,
        width: int = 1024,
        guidance: float = 1.0,
        image_paths: list[str] | None = None,
    ) -> FakeGeneratedImage:
        self.threads.add(threading.get_ident())
        self.last_call = dict(
            seed=seed,
            prompt=prompt,
            steps=num_inference_steps,
            height=height,
            width=width,
            guidance=guidance,
            image_paths=image_paths,
        )
        if FakeFlux2KleinEdit.fail_with is not None:
            raise FakeFlux2KleinEdit.fail_with
        config = types.SimpleNamespace(num_inference_steps=num_inference_steps)
        for callback in self.callbacks.in_loop:
            for step in range(num_inference_steps):
                callback.call_in_loop(
                    t=step, seed=seed, prompt=prompt, latents=None, config=config, time_steps=None
                )
        return FakeGeneratedImage(Image.new("RGB", (width, height), (200, 30, 30)))


class FakeFlux3KleinEdit:
    """Stands in for mflux's FLUX 3 edit variant (keeps a prompt cache like the real one)."""

    instances: ClassVar[list["FakeFlux3KleinEdit"]] = []
    fail_with: ClassVar[Exception | None] = None

    def __init__(
        self,
        quantize: int | None = None,
        model_path: str | None = None,
        model_config: object = None,
    ) -> None:
        self.quantize = quantize
        self.model_path = model_path
        self.model_config = model_config
        self.callbacks = FakeCallbacks(in_loop=[], before_loop=[])
        self.prompt_cache: dict[str, object] = {}
        self.last_call: dict[str, Any] = {}
        self.reference_size: tuple[int, int] | None = None
        self.threads: set[int] = {threading.get_ident()}
        FakeFlux3KleinEdit.instances.append(self)

    def generate_image(
        self,
        seed: int,
        prompt: str,
        image_paths: list[str],
        num_inference_steps: int | None = None,
        height: int | None = None,
        width: int | None = None,
        guidance: float | None = None,
    ) -> FakeGeneratedImage:
        self.last_call = dict(
            seed=seed,
            prompt=prompt,
            steps=num_inference_steps,
            height=height,
            width=width,
            guidance=guidance,
            image_paths=image_paths,
        )
        self.threads.add(threading.get_ident())
        with Image.open(image_paths[0]) as reference:
            self.reference_size = reference.size
        self.prompt_cache[prompt] = object()
        if FakeFlux3KleinEdit.fail_with is not None:
            raise FakeFlux3KleinEdit.fail_with
        steps = num_inference_steps or 16
        config = types.SimpleNamespace(num_inference_steps=steps)
        for callback in self.callbacks.in_loop:
            for step in range(steps):
                callback.call_in_loop(
                    t=step, seed=seed, prompt=prompt, latents=None, config=config, time_steps=None
                )
        assert width is not None and height is not None
        return FakeGeneratedImage(Image.new("RGB", (width, height), (30, 30, 200)))


class FakeQwenImageEdit:
    """Stands in for mflux's Qwen-Image-Edit variant (the camera-angle engine)."""

    instances: ClassVar[list["FakeQwenImageEdit"]] = []
    fail_with: ClassVar[Exception | None] = None

    def __init__(
        self,
        model_config: object = None,
        quantize: int | None = None,
        model_path: str | None = None,
        lora_paths: list[str] | None = None,
        lora_scales: list[float] | None = None,
    ) -> None:
        self.model_config = model_config
        self.quantize = quantize
        self.model_path = model_path
        self.lora_paths = lora_paths
        self.lora_scales = lora_scales
        self.callbacks = FakeCallbacks(in_loop=[], before_loop=[])
        self.last_call: dict[str, Any] = {}
        self.threads: set[int] = {threading.get_ident()}
        FakeQwenImageEdit.instances.append(self)

    def generate_image(
        self,
        seed: int,
        prompt: str,
        image_paths: list[str],
        num_inference_steps: int = 4,
        height: int | None = None,
        width: int | None = None,
        guidance: float = 4.0,
        scheduler: str = "linear",
        negative_prompt: str | None = None,
    ) -> FakeGeneratedImage:
        self.threads.add(threading.get_ident())
        self.last_call = dict(
            seed=seed,
            prompt=prompt,
            image_paths=image_paths,
            steps=num_inference_steps,
            height=height,
            width=width,
            guidance=guidance,
            scheduler=scheduler,
            negative_prompt=negative_prompt,
        )
        if FakeQwenImageEdit.fail_with is not None:
            raise FakeQwenImageEdit.fail_with
        config = types.SimpleNamespace(num_inference_steps=num_inference_steps)
        for callback in self.callbacks.in_loop:
            for step in range(num_inference_steps):
                callback.call_in_loop(
                    t=step, seed=seed, prompt=prompt, latents=None, config=config, time_steps=None
                )
        assert width is not None and height is not None
        return FakeGeneratedImage(Image.new("RGB", (width, height), (30, 200, 30)))


@dataclass
class FakeLoRATarget:
    model_path: str
    possible_up_patterns: list[str]
    possible_down_patterns: list[str]
    possible_alpha_patterns: list[str]


class FakeQwenLoRAMapping:
    @staticmethod
    def get_mapping() -> list[Any]:
        return [
            FakeLoRATarget(
                model_path="transformer_blocks.{block}.attn.to_q",
                possible_up_patterns=[],
                possible_down_patterns=[],
                possible_alpha_patterns=[],
            )
        ]


class FakeMemorySaver:
    instances: ClassVar[list["FakeMemorySaver"]] = []

    def __init__(
        self,
        model: Any = None,
        keep_transformer: bool = True,
        keep_text_encoder: bool = False,
        **_kwargs: Any,
    ) -> None:
        del model
        self.keep_transformer = keep_transformer
        self.keep_text_encoder = keep_text_encoder
        self.peak_memory = 0
        FakeMemorySaver.instances.append(self)

    def call_before_loop(self, **_kwargs: Any) -> None:
        pass

    def call_in_loop(self, **_kwargs: Any) -> None:
        pass


def install_fake_mflux(monkeypatch: pytest.MonkeyPatch) -> None:
    """Registers fake mflux modules for the duration of the test and resets fake state."""

    def module(name: str) -> Any:
        fake = types.ModuleType(name)
        monkeypatch.setitem(sys.modules, name, fake)
        return fake

    root = module("mflux")
    models = module("mflux.models")
    common = module("mflux.models.common")
    config = module("mflux.models.common.config")
    callbacks = module("mflux.callbacks")
    instances = module("mflux.callbacks.instances")
    memory_saver = module("mflux.callbacks.instances.memory_saver")
    flux2 = module("mflux.models.flux2")
    variants = module("mflux.models.flux2.variants")
    flux3 = module("mflux.models.flux3")
    flux3_variants = module("mflux.models.flux3.variants")
    qwen = module("mflux.models.qwen")
    qwen_variants = module("mflux.models.qwen.variants")
    qwen_edit = module("mflux.models.qwen.variants.edit")
    qwen_edit_module = module("mflux.models.qwen.variants.edit.qwen_image_edit")
    qwen_txt2img = module("mflux.models.qwen.variants.txt2img")
    qwen_image = module("mflux.models.qwen.variants.txt2img.qwen_image")
    qwen_weights = module("mflux.models.qwen.weights")
    qwen_mapping = module("mflux.models.qwen.weights.qwen_lora_mapping")
    lora = module("mflux.models.common.lora")
    lora_mapping_pkg = module("mflux.models.common.lora.mapping")
    lora_mapping = module("mflux.models.common.lora.mapping.lora_mapping")

    root.models = models
    models.common = common
    models.flux2 = flux2
    models.flux3 = flux3
    flux3.variants = flux3_variants
    common.config = config
    callbacks.instances = instances
    instances.memory_saver = memory_saver
    flux2.variants = variants
    models.qwen = qwen
    qwen.variants = qwen_variants
    qwen_variants.edit = qwen_edit
    qwen_edit.qwen_image_edit = qwen_edit_module
    qwen_variants.txt2img = qwen_txt2img
    qwen_txt2img.qwen_image = qwen_image
    qwen.weights = qwen_weights
    qwen_weights.qwen_lora_mapping = qwen_mapping
    common.lora = lora
    lora.mapping = lora_mapping_pkg
    lora_mapping_pkg.lora_mapping = lora_mapping

    class ModelConfig:
        @staticmethod
        def flux2_klein_4b() -> object:
            return "flux2-klein-4b-config"

        @staticmethod
        def flux2_klein_base_4b() -> object:
            return "flux2-klein-base-4b-config"

        @staticmethod
        def flux3_image_klein() -> object:
            return "flux3-image-klein-config"

        @staticmethod
        def qwen_image_edit_2511() -> object:
            return "qwen-image-edit-2511-config"

    config.ModelConfig = ModelConfig
    memory_saver.MemorySaver = FakeMemorySaver
    variants.Flux2KleinEdit = FakeFlux2KleinEdit
    flux3_variants.Flux3KleinEdit = FakeFlux3KleinEdit
    qwen_edit_module.QwenImageEdit = FakeQwenImageEdit
    # A fresh class per test: the provider patches `get_mapping` in place.
    qwen_mapping.QwenLoRAMapping = type(
        "QwenLoRAMapping", (), {"get_mapping": staticmethod(FakeQwenLoRAMapping.get_mapping)}
    )
    qwen_image.QwenImage = type(
        "QwenImage",
        (),
        {"compute_guided_noise": staticmethod(lambda pos, neg, g: neg + g * (pos - neg))},
    )
    lora_mapping.LoRATarget = FakeLoRATarget
    monkeypatch.setattr("app.services.inference.mflux_engine.ml_available", lambda: True)

    FakeFlux2KleinEdit.instances = []
    FakeFlux2KleinEdit.fail_with = None
    FakeFlux3KleinEdit.instances = []
    FakeFlux3KleinEdit.fail_with = None
    FakeQwenImageEdit.instances = []
    FakeQwenImageEdit.fail_with = None
    FakeMemorySaver.instances = []


class RecordingProgress:
    def __init__(self) -> None:
        self.loading: list[bool] = []
        self.steps: list[tuple[int, int]] = []
        self.on_step: Callable[[int, int], None] | None = None

    async def loading_model(self) -> None:
        self.loading.append(True)

    async def running(self) -> None:
        """Cloud-style progress: the test only needs the call to exist."""

    async def step(self, step: int, total_steps: int) -> None:
        self.steps.append((step, total_steps))
        if self.on_step is not None:
            self.on_step(step, total_steps)


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def run(coro: Any) -> Any:
    return asyncio.run(coro)
