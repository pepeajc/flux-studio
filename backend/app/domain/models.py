"""Model registry domain: what a model is (definition) and what state it is in (runtime).

The frontend works with profiles, never with model internals. See docs/glossary.md.
"""

from dataclasses import dataclass
from enum import StrEnum


class ModelProfile(StrEnum):
    QUALITY = "quality"
    FAST = "fast"
    TRAINING = "training"
    # Camera-angle edits (ADR 0013): only chosen explicitly, never by Auto.
    ANGLES = "angles"


class Capability(StrEnum):
    IMAGE_EDIT = "image_edit"
    LORA_TRAINING = "lora_training"


class Verification(StrEnum):
    """Whether the facts in a definition were checked against official sources and on the M4.

    Anything `unverified` is a planning assumption, not a fact (see docs/research/README.md).
    """

    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class RuntimeStatus(StrEnum):
    NOT_INSTALLED = "not_installed"
    AVAILABLE = "available"
    LOADING = "loading"
    LOADED = "loaded"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ModelDefinition:
    id: str
    name: str
    family: str
    profile: ModelProfile
    # Fields left as None are unknown until verified; never fill them with guesses.
    variant: str | None
    source: str | None
    license: str | None
    estimated_memory_bytes: int | None
    # What the product intends to use the model for. Only confirmed when verified.
    target_capabilities: tuple[Capability, ...]
    verification: Verification
    notes: str
    # What this engine actually accepts (B-02). None = provisional generic UI parameters.
    engine_spec: "EngineSpec | None" = None
    # Runs on a remote provider: choosing it sends the image off the machine (ADR 0015).
    cloud: bool = False


@dataclass(frozen=True, slots=True)
class ParameterSpec:
    """Range and default of one generation parameter for one engine.

    `adjustable=False` means the engine pins it (distilled model, fixed guidance): the UI hides
    the control instead of offering a range it cannot apply.
    """

    key: str  # "steps" | "guidance"; seed is universal and not specified per engine
    min: float
    max: float
    default: float
    step: float
    adjustable: bool


@dataclass(frozen=True, slots=True)
class EngineSpec:
    """Engine limits verified on the target hardware (B-01/B-02). None = unknown."""

    max_prompt_tokens: int | None
    max_megapixels: float | None
    dimension_multiple: int | None
    parameters: tuple[ParameterSpec, ...]


@dataclass(frozen=True, slots=True)
class ModelRuntime:
    model_id: str
    status: RuntimeStatus
    detail: str | None = None
