// Public API types, aliased from the generated `api.gen.ts` (ADR 0008).
// The generated file mirrors the OpenAPI schema of the backend (backend/app/schemas),
// dumped by `scripts/dump_openapi.py`. Regenerate with `make api-types`.
// `null` in a model field means unknown/unverified, never "none".

import type { components } from './api.gen'

type Schemas = components['schemas']

/** `GET /api/v1/health` — `HealthResponse` in `backend/app/schemas/health.py`. */
export type HealthResponse = Schemas['HealthResponse']

/** `PlatformInfo` in `backend/app/schemas/system.py`. */
export type PlatformInfo = Schemas['PlatformInfo']

/** `MemoryInfo` in `backend/app/schemas/system.py`. */
export type MemoryInfo = Schemas['MemoryInfo']

/** `GET /api/v1/system/resources` — `SystemResourcesResponse`. */
export type SystemResourcesResponse = Schemas['SystemResourcesResponse']

// ---- Enums and literals in `backend/app/schemas/models.py` and `backend/app/domain/models.py`.

export type ModelProfile = Schemas['ModelProfile']
export type Capability = Schemas['Capability']
export type Verification = Schemas['Verification']
export type RuntimeStatus = Schemas['RuntimeStatus']

/** `ModelRuntimeInfo` in `backend/app/schemas/models.py`. */
export type ModelRuntimeInfo = Schemas['ModelRuntimeInfo']

/** `ParameterSpecInfo` in `backend/app/schemas/models.py` (B-02). */
export type ParameterSpecInfo = Schemas['ParameterSpecInfo']

/** `EngineSpecInfo` in `backend/app/schemas/models.py` (B-02). `null` = unverified. */
export type EngineSpecInfo = Schemas['EngineSpecInfo']

/** `ModelInfo` in `backend/app/schemas/models.py`. */
export type ModelInfo = Schemas['ModelInfo']

/** `GET /api/v1/models` — `ModelsResponse`. */
export type ModelsResponse = Schemas['ModelsResponse']

// ---- Jobs, generations, history — `backend/app/schemas/jobs.py` and `backend/app/domain/jobs.py`.

export type JobStatus = Schemas['JobStatus']

/** `ErrorKind` in `backend/app/domain/jobs.py`. */
export type ServerErrorKind = Schemas['ErrorKind']

export type ErrorInfo = Schemas['ErrorInfo']

/** Body of every domain error response. */
export type ErrorResponse = Schemas['ErrorResponse']

export type JobResponse = Schemas['JobResponse']

/** `GenerationParametersSchema` in `backend/app/schemas/jobs.py`. */
export type GenerationParametersPayload = Schemas['GenerationParametersSchema']

/** Served at `GET /api/v1/assets/{id}`. */
export type AssetInfo = Schemas['AssetInfo']

export type EngineInfo = Schemas['EngineInfo']

export type GenerationResponse = Schemas['GenerationResponse']

/** `GET /api/v1/history`. */
export type HistoryPage = Schemas['HistoryPage']

/** Mirror of `DeletionResult` (backend/app/schemas/jobs.py): `DELETE /history[/{id}]`. */
export type DeletionResult = Schemas['DeletionResult']

// ---- Storage maintenance — `backend/app/schemas/maintenance.py` (B-04).

/** `GET /api/v1/maintenance/storage`. */
export type StorageUsage = Schemas['StorageUsage']

/** `POST /api/v1/maintenance/cleanup`. */
export type CleanupResult = Schemas['CleanupResult']

// ---- Datasets — `backend/app/schemas/datasets.py` and `backend/app/domain/datasets.py` (phase 6).

export type DatasetMode = Schemas['DatasetMode']

/** Body of `POST /api/v1/datasets`. */
export type DatasetCreatePayload = Schemas['DatasetCreate']

export type DatasetResponse = Schemas['DatasetResponse']

/** `GET /api/v1/datasets`. */
export type DatasetPage = Schemas['DatasetPage']

export type DatasetItemResponse = Schemas['DatasetItemResponse']

/** `GET /api/v1/datasets/{id}/items`. */
export type DatasetItemsPage = Schemas['DatasetItemsPage']

/** `POST /api/v1/datasets/{id}/export`. */
export type ExportResult = Schemas['ExportResult']

// ---- Training runs — `backend/app/schemas/training.py` (phase 6).

/** `GET /api/v1/trainings/bases`. */
export type TrainableBaseInfo = Schemas['TrainableBaseInfo']

/** Body of `POST /api/v1/trainings`. */
export type TrainingCreatePayload = Schemas['TrainingCreate']

/** The latest resumable checkpoint of a run. */
export type CheckpointInfo = Schemas['CheckpointInfo']

/** The adapter a completed run produced. */
export type LoraAdapterInfo = Schemas['LoraAdapterInfo']

export type TrainingResponse = Schemas['TrainingResponse']

/** `GET /api/v1/trainings`. */
export type TrainingPage = Schemas['TrainingPage']

/** `GET /api/v1/loras`: an adapter the editor can apply, with its only compatible engine. */
export type LoraSummary = Schemas['LoraSummary']

/** LoRA applied to an edit (`lora` field of `POST /generations` and of a generation). */
export type GenerationLora = Schemas['GenerationLora']

/** Predefined camera angle of the angle engine (`CameraAngle` in backend/app/schemas/jobs.py). */
export type CameraAngle = NonNullable<GenerationResponse['angle']>

/** Colour effect applied to an edit's result (`effect` of `POST /generations` and of a generation). */
export type GenerationEffect = Schemas['GenerationEffectSchema']

// ---- Pronósticos: NBA matchup images — `backend/app/schemas/pronosticos.py`.

/** `PronosticoTeam` in `backend/app/schemas/pronosticos.py`. */
export type PronosticoTeam = Schemas['PronosticoTeam']

/** `GET /api/v1/pronosticos/teams` — `PronosticoTeamsResponse`. */
export type PronosticoTeamsResponse = Schemas['PronosticoTeamsResponse']

/** `POST /api/v1/pronosticos/batch`: every pair of the chosen teams (B-38). */
export type PronosticoBatchPayload = Schemas['PronosticoBatchRequest']

/** Progress of a batch; its ZIP can be downloaded once `status` is `completed`. */
export type PronosticoBatch = Schemas['PronosticoBatchResponse']

/** One output format with the pixel size it produces (`PronosticoAspectInfo`). */
export type PronosticoAspectInfo = Schemas['PronosticoAspectInfo']

/** One way of meeting the two colour fields (`PronosticoSplitInfo`). */
export type PronosticoSplitInfo = Schemas['PronosticoSplitInfo']

/** Body of `POST /api/v1/pronosticos/render`. */
export type PronosticoRenderPayload = Schemas['PronosticoRenderRequest']

/** Output format id the backend publishes; do not hard-code the list in the UI. */
export type PronosticoAspect = PronosticoRenderPayload['aspect']

/** Split style id the backend publishes (`diagonal`, `zigzag`, `wave`). */
export type PronosticoSplit = NonNullable<PronosticoRenderPayload['split']>

// ---- Efectos: gradient-map colour effect — `backend/app/schemas/effects.py`.

/** `GET /api/v1/effects/palettes` — `EffectPalettesResponse`. */
export type EffectPalettesResponse = Schemas['EffectPalettesResponse']

/** A ready-made palette: stops from shadows to highlights and its usual intensity. */
export type EffectPalette = Schemas['EffectPalette']

/** A palette of three colours saved by the user (`/effects/saved-palettes`). */
export type SavedPalette = Schemas['SavedPaletteResponse']

/** Body of `POST /effects/saved-palettes`. */
export type SavedPaletteInput = Schemas['SavedPaletteCreate']

/** `POST /api/v1/effects/focus` — where the spotlight should go by default. */
export type EffectFocusSuggestion = Schemas['EffectFocusSuggestion']

/** Spotlight placement: centre as 0..1 of the photo, falloff size, strength and shape. */
export interface EffectFocus {
  x: number
  y: number
  /** Falloff scale as a share of the photo's longest side. */
  size: number
  /** 0 to 1: how much light the centre gets. */
  strength: number
  /** Glow width over height: 1 is a circle, above 1 an ellipse stretched sideways. */
  ratio: number
  /** Glow colour as #RRGGBB; white is the classic soft light. */
  color: string
}

/** Most spotlights one effect can have (`MAX_FOCI` in backend/app/schemas/effects.py). */
export const MAX_FOCI = 5
/** Range of a spotlight's shape (`MIN_FOCUS_RATIO`/`MAX_FOCUS_RATIO` in the backend). */
export const FOCUS_RATIO = { min: 0.25, max: 4 } as const

/** Most photos one batch takes (mirrors the backend's `MAX_BATCH`). */
export const MAX_BATCH = 30

/** What `POST /api/v1/effects/render-batch` takes: the photos and one effect for all. */
export interface EffectBatchPayload {
  images: File[]
  palette?: string
  colors?: { shadows: string; midtones: string; highlights: string }
  intensity: number
  /** One spotlight without position: it goes on each photo's main face. */
  spotlight?: { size: number; strength: number; ratio: number; color: string }
  /** 0 to 1: how much of its original colours the main subject keeps (0 or absent: none). */
  protect_subject?: number
}

/** What `POST /api/v1/effects/render` takes besides the photo (multipart form fields). */
export interface EffectRenderPayload {
  image: Blob
  /** Palette id; ignored when the three custom colours are given. */
  palette?: string
  /** `#RRGGBB` shadows, midtones and highlights, the three together. */
  colors?: { shadows: string; midtones: string; highlights: string }
  /** 0 to 1: how much of the gradient is blended over the photo. */
  intensity: number
  /** Optional spotlights over the result. */
  foci?: EffectFocus[]
  /** 0 to 1: how much of its original colours the main subject keeps (0 or absent: none). */
  protect_subject?: number
}

// ---- Presets and batches for ContentCreator — `backend/app/schemas/batches.py` (B-40, ADR 0019).

/** What is done to an image: a camera angle, a colour effect, or both. */
export type Treatment = Schemas['TreatmentSchema']

/** Body of `POST /presets` and `PUT /presets/{id}`. */
export type PresetInput = Schemas['PresetBody']

/** A saved preset, with its estimate per image on the M4. */
export type Preset = Schemas['PresetResponse']

/** The copy of a preset a batch keeps (editing the preset does not change it). */
export type PresetSnapshot = Schemas['PresetSnapshotSchema']

export type BatchStatus = Schemas['BatchStatus']
export type BatchItemStatus = Schemas['BatchItemStatus']

/** One image of a batch, with its result once completed. */
export type BatchItem = Schemas['BatchItemResponse']

/** `GET /api/v1/batches/{id}`. */
export type Batch = Schemas['BatchResponse']

/** `GET /api/v1/batches`. */
export type BatchPage = Schemas['BatchPage']

/** Most images one batch takes (`MAX_BATCH_IMAGES` in backend/app/schemas/batches.py). */
export const MAX_BATCH_IMAGES = 50
