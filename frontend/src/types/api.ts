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
  runtime: ModelRuntimeInfo
}

/** `GET /api/v1/models` — mirrors `ModelsResponse`. */
export interface ModelsResponse {
  models: ModelInfo[]
}
