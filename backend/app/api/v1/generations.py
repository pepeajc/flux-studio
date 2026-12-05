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
from app.schemas.jobs import (
    GenerationParametersSchema,
    GenerationResponse,
    ModelPreference,
    error_responses,
)
from app.services.generations import NewGeneration, create_generation

router = APIRouter(prefix="/generations", tags=["generations"])

ERRORS = error_responses(
    {
        status.HTTP_409_CONFLICT: "No engine installed",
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
) -> GenerationResponse:
    """Queues an edit. Follow it with `GET /jobs/{job.id}/events` (SSE)."""
    try:
        parsed = GenerationParametersSchema.model_validate_json(parameters)
    except ValidationError as error:
        raise InvalidInputError("Los parámetros de la edición no son válidos.") from error

    # Read one byte past the limit to detect oversized files without loading arbitrary sizes.
    data = await image.read(settings.max_upload_bytes + 1)
    return await create_generation(
        NewGeneration(
            image=data,
            filename=image.filename,
            prompt=prompt,
            model_preference=model_preference,
            parameters=parsed,
        ),
        settings=settings,
        db=db,
        files=files,
        providers=providers,
        manager=manager,
    )
