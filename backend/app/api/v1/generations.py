from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status
from pydantic import ValidationError

from app.api.deps import (
    DatabaseDep,
    FileStoreDep,
    JobManagerDep,
    ProvidersDep,
    SettingsDep,
)
from app.core.errors import InvalidInputError
from app.schemas.effects import GenerationEffectSchema
from app.schemas.jobs import (
    CameraAngle,
    GenerationLora,
    GenerationParametersSchema,
    GenerationResponse,
    ModelPreference,
    error_responses,
)
from app.services.generations import NewGeneration, create_generation

router = APIRouter(prefix="/generations", tags=["generations"])

ERRORS = error_responses(
    {
        status.HTTP_409_CONFLICT: "No engine installed, or LoRA incompatible with the engine",
        status.HTTP_413_CONTENT_TOO_LARGE: "File too large",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid input",
    }
)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=GenerationResponse,
    responses=ERRORS,
)
async def post_generation(
    image: Annotated[UploadFile, File(description="PNG, JPEG, WebP or AVIF")],
    prompt: Annotated[str, Form()],
    settings: SettingsDep,
    db: DatabaseDep,
    files: FileStoreDep,
    providers: ProvidersDep,
    manager: JobManagerDep,
    model_preference: Annotated[ModelPreference, Form()] = "auto",
    parameters: Annotated[str, Form(description="JSON: {seed, steps, guidance}")] = "{}",
    max_input_side: Annotated[
        int | None,
        Form(
            description=(
                "Longest side of the working copy in px. The stored original is kept and the "
                "copy is never upscaled."
            )
        ),
    ] = None,
    lora: Annotated[
        str | None,
        Form(description="JSON: {adapter_id, scale}. The adapter's base picks the engine."),
    ] = None,
    angle: Annotated[
        CameraAngle | None,
        Form(
            description="Camera angle. Required with `model_preference=angles`, refused otherwise."
        ),
    ] = None,
    effect: Annotated[
        str | None,
        Form(
            description=(
                "JSON: {palette | colors, intensity, focus}. Colour effect applied to the "
                "result, with any engine."
            )
        ),
    ] = None,
) -> GenerationResponse:
    """Queues an edit. Follow it with `GET /jobs/{job.id}/events` (SSE)."""
    try:
        parsed = GenerationParametersSchema.model_validate_json(parameters)
    except ValidationError as error:
        raise InvalidInputError("Los parámetros de la edición no son válidos.") from error
    try:
        parsed_lora = GenerationLora.model_validate_json(lora) if lora else None
    except ValidationError as error:
        raise InvalidInputError("El adaptador LoRA indicado no es válido.") from error

    try:
        parsed_effect = GenerationEffectSchema.model_validate_json(effect) if effect else None
    except ValidationError as error:
        raise InvalidInputError("El efecto indicado no es válido.") from error

    # Read one byte past the limit to detect oversized files without loading arbitrary sizes.
    data = await image.read(settings.max_upload_bytes + 1)
    return await create_generation(
        NewGeneration(
            image=data,
            filename=image.filename,
            prompt=prompt,
            model_preference=model_preference,
            parameters=parsed,
            lora=parsed_lora,
            angle=angle,
            max_input_side=max_input_side,
            effect=parsed_effect.to_domain() if parsed_effect else None,
        ),
        settings=settings,
        db=db,
        files=files,
        providers=providers,
        manager=manager,
    )
