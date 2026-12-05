// Mirrors of the backend Pydantic schemas (backend/app/schemas). Keep both sides in sync.
// `null` in a model field means unknown/unverified, never "none".

/** `GET /api/v1/health` — mirrors `backend/app/schemas/health.py`. */
export interface HealthResponse {
  status: 'ok'
  app_name: string
  version: string
  api_version: 'v1'
  environment: string
}

/** Mirrors `PlatformInfo` in `backend/app/schemas/system.py`. */
export interface PlatformInfo {
  os: string
  os_version: string
  architecture: string
  chip: string | null
  apple_silicon: boolean
  python_version: string
}

/** Mirrors `MemoryInfo` in `backend/app/schemas/system.py`. */
export interface MemoryInfo {
  total_bytes: number
  available_bytes: number
  used_percent: number
}

/** `GET /api/v1/system/resources` — mirrors `SystemResourcesResponse`. */
export interface SystemResourcesResponse {
  platform: PlatformInfo
  memory: MemoryInfo
}

/** Mirrors the enums in `backend/app/domain/models.py`. */
export type ModelProfile = 'quality' | 'fast' | 'training'
export type Capability = 'image_edit' | 'lora_training'
export type Verification = 'unverified' | 'verified'
export type RuntimeStatus = 'not_installed' | 'available' | 'loading' | 'loaded' | 'error'

/** Mirrors `ModelRuntimeInfo` in `backend/app/schemas/models.py`. */
export interface ModelRuntimeInfo {
  status: RuntimeStatus
  detail: string | null
}

/** Mirrors `ParameterSpecInfo` in `backend/app/schemas/models.py` (B-02). */
export interface ParameterSpecInfo {
  key: 'steps' | 'guidance'
  min: number
  max: number
  default: number
  step: number
  /** false: the engine pins the parameter; the UI hides the control. */
  adjustable: boolean
}

/** Mirrors `EngineSpecInfo` in `backend/app/schemas/models.py` (B-02). `null` = unverified. */
export interface EngineSpecInfo {
  max_prompt_tokens: number | null
  max_megapixels: number | null
  dimension_multiple: number | null
  parameters: ParameterSpecInfo[]
}

/** Mirrors `ModelInfo` in `backend/app/schemas/models.py`. */
export interface ModelInfo {
  id: string
  name: string
  family: string
  profile: ModelProfile
  variant: string | null
  source: string | null
  license: string | null
  estimated_memory_bytes: number | null
  target_capabilities: Capability[]
  verification: Verification
  notes: string
  engine_spec: EngineSpecInfo | null
  runtime: ModelRuntimeInfo
}

/** `GET /api/v1/models` — mirrors `ModelsResponse`. */
export interface ModelsResponse {
  models: ModelInfo[]
  /** Development-only simulated engine can run edits when no model is installed. */
  simulated_engine_available: boolean
}

// ---- Jobs, generations, history — mirror `backend/app/schemas/jobs.py` and `domain/jobs.py`.

export type JobStatus =
  | 'queued'
  | 'preparing'
  | 'loading_model'
  | 'running'
  | 'saving'
  | 'completed'
  | 'failed'
  | 'cancelled'

export type ServerErrorKind =
  | 'not_installed'
  | 'out_of_memory'
  | 'license'
  | 'invalid_input'
  | 'inference'
  | 'cancelled'
  | 'interrupted'
  | 'not_found'
  | 'conflict'

export interface ErrorInfo {
  kind: ServerErrorKind
  message: string
}

/** Body of every domain error response. */
export interface ErrorResponse {
  error: ErrorInfo
}

export interface JobResponse {
  id: string
  status: JobStatus
  step: number | null
  total_steps: number | null
  error: ErrorInfo | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface GenerationParametersPayload {
  seed: number | null
  steps: number
  guidance: number
}

/** Served at `GET /api/v1/assets/{id}`. */
export interface AssetInfo {
  id: string
  mime_type: string
  width: number
  height: number
  size_bytes: number
  filename: string
}

export interface EngineInfo {
  id: string
  name: string
  simulated: boolean
}

export interface GenerationResponse {
  id: string
  prompt: string
  model_preference: 'auto' | 'quality' | 'fast'
  parameters: GenerationParametersPayload
  seed_used: number | null
  engine: EngineInfo | null
  duration_ms: number | null
  created_at: string
  job: JobResponse
  input: AssetInfo
  input_thumbnail: AssetInfo
  output: AssetInfo | null
  output_thumbnail: AssetInfo | null
}

/** `GET /api/v1/history`. */
export interface HistoryPage {
  items: GenerationResponse[]
  total: number
  limit: number
  offset: number
}

/** Mirror of `DeletionResult` (backend/app/schemas/jobs.py): `DELETE /history[/{id}]`. */
export interface DeletionResult {
  deleted: number
}
