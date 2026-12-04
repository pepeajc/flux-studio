"""Model registry domain: what a model is (definition) and what state it is in (runtime).

The frontend works with profiles, never with model internals. See docs/glossary.md.
"""

from dataclasses import dataclass
from enum import StrEnum


class ModelProfile(StrEnum):
    QUALITY = "quality"
    FAST = "fast"
    TRAINING = "training"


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


@dataclass(frozen=True, slots=True)
class ModelRuntime:
    model_id: str
    status: RuntimeStatus
    detail: str | None = None
