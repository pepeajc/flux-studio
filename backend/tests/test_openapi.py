"""B-08: every contract in `app/schemas` is published in the OpenAPI schema, so the
generated TypeScript types (frontend/src/types/api.gen.ts) cannot silently miss one."""

import importlib
import json
import pkgutil
from pathlib import Path
from typing import get_type_hints

from pydantic import BaseModel

from app.core.config import REPO_ROOT
from app.main import create_app
from tests.conftest import make_settings

SCHEMAS_PACKAGE = "app.schemas"


def named_schema_models() -> dict[str, type[BaseModel]]:
    """Every Pydantic model defined in `app/schemas`, by class name."""
    modules = [name for _, name, _ in pkgutil.iter_modules([SCHEMAS_PACKAGE.replace(".", "/")])]
    models: dict[str, type[BaseModel]] = {}
    for module_name in modules:
        module = importlib.import_module(f"{SCHEMAS_PACKAGE}.{module_name}")
        for name in dir(module):
            obj = getattr(module, name)
            if (
                isinstance(obj, type)
                and issubclass(obj, BaseModel)
                and obj.__module__ == module.__name__
            ):
                models[name] = obj
    assert models, "No schemas found: did app/schemas move?"
    return models


def test_openapi_publishes_every_schema_model(tmp_path: Path) -> None:
    schema = create_app(make_settings(tmp_path / "storage")).openapi()
    published = set(schema["components"]["schemas"])

    missing = set(named_schema_models()) - published
    assert not missing, f"Schemas missing from the OpenAPI schema: {sorted(missing)}"


def test_openapi_dumped_file_is_up_to_date(tmp_path: Path) -> None:
    # `scripts/dump_openapi.py` writes `app.openapi()` verbatim; the committed file must
    # match the app, or the generated TypeScript types drift from the backend.
    dumped = REPO_ROOT / "frontend" / "src" / "types" / "openapi.json"
    assert dumped.exists(), "frontend/src/types/openapi.json is missing; run `make api-types`"

    schema = create_app(make_settings(tmp_path / "storage")).openapi()
    assert json.loads(dumped.read_text()) == schema


def test_schemas_build_complete_json_schemas() -> None:
    # `get_type_hints` resolves forward references; a model whose hints fail would generate
    # an incomplete contract.
    for name, model in named_schema_models().items():
        get_type_hints(model)  # raises if the model cannot resolve its fields
        assert model.model_json_schema(), f"{name} cannot build a JSON schema"
