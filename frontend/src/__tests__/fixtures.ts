import {
  EngineError,
  type GenerationRequest,
  type GenerationResult,
  type JobProgress,
} from '@/services/generation'
import type {
  AssetInfo,
  Batch,
  BatchItem,
  Preset,
  DatasetItemResponse,
  DatasetResponse,
  GenerationResponse,
  HealthResponse,
  JobResponse,
  LoraSummary,
  ModelInfo,
  EffectPalettesResponse,
  SavedPalette,
  PronosticoTeamsResponse,
  StorageUsage,
  SystemResourcesResponse,
  TrainableBaseInfo,
  TrainingResponse,
} from '@/types/api'

export const GIB = 1024 ** 3

export const healthFixture: HealthResponse = {
  status: 'ok',
  app_name: 'Flux Studio',
  version: '0.1.0',
  api_version: 'v1',
  environment: 'development',
}

export const resourcesFixture: SystemResourcesResponse = {
  platform: {
    os: 'macOS',
    os_version: '27.2.1',
    architecture: 'arm64',
    chip: 'Apple M4',
    apple_silicon: true,
    python_version: '3.13.5',
  },
  memory: { total_bytes: 24 * GIB, available_bytes: 6 * GIB, used_percent: 75 },
}

export function storageUsageFixture(overrides: Partial<StorageUsage> = {}): StorageUsage {
  return {
    total_bytes: 512 * 1024 ** 2,
    orphan_files: 0,
    orphan_bytes: 0,
    unreferenced_assets: 0,
    unreferenced_bytes: 0,
    ...overrides,
  }
}

export function modelFixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return {
    id: 'flux3-image-klein',
    name: 'FLUX 3 Image Klein',
    family: 'flux3',
    profile: 'quality',
    variant: 'destilado (16 pasos), MLX q4',
    source: null,
    license: null,
    estimated_memory_bytes: null,
    target_capabilities: ['image_edit'],
    verification: 'unverified',
    notes: 'Motor QUALITY.',
    engine_spec: null,
    cloud: false,
    runtime: { status: 'not_installed', detail: 'Todavía no hay un motor implementado.' },
    ...overrides,
  }
}

/** Verified FAST engine as the backend publishes it (engine spec from the M4 benchmark). */
export const kleinEngineSpecFixture: ModelInfo['engine_spec'] = {
  max_prompt_tokens: 256,
  max_megapixels: 4,
  dimension_multiple: 16,
  parameters: [
    { key: 'steps', min: 4, max: 4, default: 4, step: 1, adjustable: false },
    { key: 'guidance', min: 1, max: 1, default: 1, step: 1, adjustable: false },
  ],
}

export function cloudFixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return modelFixture({
    id: 'flux2-klein-4b-cloudflare',
    name: 'FLUX.2 Klein 4B (nube)',
    family: 'flux2',
    profile: 'fast',
    variant: 'destilado (4 pasos, guidance 1.0) · Cloudflare Workers AI',
    source: '@cf/black-forest-labs/flux-2-klein-4b (Cloudflare Workers AI)',
    license: 'BFL Terms of Service',
    estimated_memory_bytes: null,
    verification: 'verified',
    engine_spec: {
      max_prompt_tokens: null,
      max_megapixels: 3.6864,
      dimension_multiple: 16,
      parameters: [
        { key: 'steps', min: 4, max: 4, default: 4, step: 1, adjustable: false },
        { key: 'guidance', min: 1, max: 1, default: 1, step: 1, adjustable: false },
      ],
    },
    notes: 'Mismo modelo que FAST, en Cloudflare.',
    cloud: true,
    runtime: { status: 'available', detail: 'Configurado.' },
    ...overrides,
  })
}

export function kleinFixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return modelFixture({
    id: 'flux2-klein-4b',
    name: 'FLUX.2 Klein 4B',
    family: 'flux2',
    profile: 'fast',
    variant: 'destilado (4 pasos, guidance 1.0)',
    source: 'black-forest-labs/FLUX.2-klein-4B (Hugging Face)',
    license: 'Apache-2.0',
    estimated_memory_bytes: 10_330_000_000,
    verification: 'verified',
    engine_spec: kleinEngineSpecFixture,
    runtime: { status: 'available', detail: 'Motor instalado; se carga al lanzar una edición.' },
    ...overrides,
  })
}

/** Verified QUALITY engine as the backend publishes it (M4 benchmark of 2026-12-05). */
export function flux3Fixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return modelFixture({
    source: 'mflux-community/flux-3-image-klein-mflux-q4 (Hugging Face)',
    license: 'FLUX Kommunity License v1.0',
    estimated_memory_bytes: 7_830_000_000,
    verification: 'verified',
    engine_spec: {
      max_prompt_tokens: 4096,
      max_megapixels: 1.05,
      dimension_multiple: 16,
      // Distilled: 16 fixed steps and no guidance at all.
      parameters: [{ key: 'steps', min: 16, max: 16, default: 16, step: 1, adjustable: false }],
    },
    runtime: { status: 'available', detail: 'Motor instalado; se carga al lanzar una edición.' },
    ...overrides,
  })
}

/** A promise that never settles, to freeze a component in its loading state. */
export function never<T>(): Promise<T> {
  return new Promise<T>(() => {})
}

export function imageFile(name = 'foto.png', type = 'image/png'): File {
  return new File([new Uint8Array(16)], name, { type })
}

/**
 * Engine whose run is driven by the test: emit progress, then succeed or fail on demand.
 * Honors the abort signal like a real engine.
 */
export function scriptedEngine() {
  let onProgress: (p: JobProgress) => void = () => {}
  let settle: { resolve: (r: GenerationResult) => void; reject: (e: unknown) => void } | null = null

  const engine = {
    id: 'scripted',
    name: 'Motor de prueba',
    simulated: true,
    runs: 0,
    lastRequest: null as GenerationRequest | null,
    run(request: GenerationRequest, progress: (p: JobProgress) => void, signal: AbortSignal) {
      engine.runs++
      engine.lastRequest = request
      onProgress = progress
      return new Promise<GenerationResult>((resolve, reject) => {
        settle = { resolve, reject }
        signal.addEventListener('abort', () =>
          reject(new EngineError('cancelled', 'Edición cancelada.')),
        )
      })
    },
    emit: (p: JobProgress) => onProgress(p),
    succeed: (overrides: Partial<GenerationResult> = {}) =>
      settle?.resolve({
        generationId: 'gen-1',
        imageUrl: 'http://api.test/assets/out-1',
        downloadUrl: 'http://api.test/assets/out-1?download=true',
        engineId: 'scripted',
        engineName: 'Motor de prueba',
        simulated: true,
        seed: 7,
        durationMs: 3200,
        ...overrides,
      }),
    fail: (error: unknown) => settle?.reject(error),
  }
  return engine
}

export function jobFixture(overrides: Partial<JobResponse> = {}): JobResponse {
  return {
    id: 'job-1',
    kind: 'generation',
    status: 'queued',
    step: null,
    total_steps: null,
    error: null,
    created_at: '2026-12-04T10:00:00+00:00',
    started_at: null,
    finished_at: null,
    ...overrides,
  }
}

const inputAsset: AssetInfo = {
  id: 'in-1',
  mime_type: 'image/png',
  width: 1200,
  height: 800,
  size_bytes: 1000,
  filename: 'foto.png',
}

export function generationFixture(overrides: Partial<GenerationResponse> = {}): GenerationResponse {
  return {
    id: 'gen-1',
    prompt: 'cambia el cielo',
    model_preference: 'auto',
    parameters: { seed: 7, steps: 4, guidance: 3.5 },
    seed_used: null,
    engine: null,
    duration_ms: null,
    created_at: '2026-12-04T10:00:00+00:00',
    job: jobFixture(),
    input: inputAsset,
    input_thumbnail: { ...inputAsset, id: 'in-thumb-1', mime_type: 'image/webp' },
    output: null,
    output_thumbnail: null,
    ...overrides,
  }
}

// ---- Datasets and training runs (phase 6).

const datasetThumb: AssetInfo = {
  id: 'ds-thumb-1',
  mime_type: 'image/webp',
  width: 512,
  height: 512,
  size_bytes: 900,
  filename: 'miniatura.webp',
}

export function datasetFixture(overrides: Partial<DatasetResponse> = {}): DatasetResponse {
  return {
    id: 'ds-1',
    name: 'retratos estudio',
    mode: 'txt2img',
    notes: null,
    item_count: 3,
    created_at: '2026-12-07T10:00:00+00:00',
    updated_at: '2026-12-07T10:00:00+00:00',
    ...overrides,
  }
}

export function datasetItemFixture(
  overrides: Partial<DatasetItemResponse> = {},
): DatasetItemResponse {
  return {
    id: 'item-1',
    position: 0,
    caption: 'retrato de estudio',
    created_at: '2026-12-07T10:00:00+00:00',
    context: null,
    context_thumbnail: null,
    target: datasetThumb,
    target_thumbnail: datasetThumb,
    ...overrides,
  }
}

/** Verified trainable bases as the backend publishes them (`GET /trainings/bases`). */
export const trainableBaseFixture: TrainableBaseInfo = {
  id: 'flux2-klein-4b',
  label: 'FLUX.2 Klein 4B (destilado)',
  hf_repo: 'black-forest-labs/FLUX.2-klein-4B',
  revision: 'e7b7dc27f91deacad38e78976d1f2b499d76a294',
  license: 'Apache-2.0',
  supports_edit: false,
  installed: true,
}

export const trainableBaseEditFixture: TrainableBaseInfo = {
  ...trainableBaseFixture,
  id: 'flux2-klein-base-4b',
  label: 'FLUX.2 Klein Base 4B',
  hf_repo: 'black-forest-labs/FLUX.2-klein-base-4B',
  revision: 'a3b4f4849157f664bdbc776fd7453c2783562f4d',
  supports_edit: true,
}

export function trainingFixture(overrides: Partial<TrainingResponse> = {}): TrainingResponse {
  return {
    id: 'run-1',
    job: jobFixture(),
    dataset_id: 'ds-1',
    mode: 'txt2img',
    base_model: 'flux2-klein-4b',
    base_revision: 'e7b7dc27f91deacad38e78976d1f2b499d76a294',
    rank: 16,
    learning_rate: 0.0001,
    num_epochs: 100,
    batch_size: 1,
    max_resolution: 512,
    seed: 42,
    save_frequency: 50,
    created_at: '2026-12-07T10:00:00+00:00',
    updated_at: '2026-12-07T10:00:00+00:00',
    latest_checkpoint: null,
    adapter: null,
    ...overrides,
  }
}

/** LoRA-only engine (ADR 0011): non-distilled, adjustable steps and guidance. */
export function kleinBaseFixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return modelFixture({
    id: 'flux2-klein-base-4b',
    name: 'FLUX.2 Klein Base 4B',
    family: 'flux2',
    profile: 'training',
    license: 'Apache-2.0',
    verification: 'verified',
    engine_spec: {
      max_prompt_tokens: 512,
      max_megapixels: 1.05,
      dimension_multiple: 16,
      parameters: [
        { key: 'steps', min: 1, max: 50, default: 50, step: 1, adjustable: true },
        { key: 'guidance', min: 1, max: 4, default: 1, step: 0.5, adjustable: true },
      ],
    },
    runtime: { status: 'available', detail: 'Motor instalado; se carga al lanzar una edición.' },
    ...overrides,
  })
}

/** Angle engine (ADR 0013): explicit only, fixed Lightning recipe. */
export function qwenAnglesFixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return modelFixture({
    id: 'qwen-image-edit-2511-angles',
    name: 'Qwen-Image-Edit-2511 · ángulos',
    family: 'qwen-image',
    profile: 'angles',
    license: 'Apache-2.0',
    verification: 'verified',
    engine_spec: {
      max_prompt_tokens: null,
      max_megapixels: 1.05,
      dimension_multiple: 16,
      parameters: [
        { key: 'steps', min: 8, max: 8, default: 8, step: 1, adjustable: false },
        { key: 'guidance', min: 1, max: 1, default: 1, step: 1, adjustable: false },
      ],
    },
    runtime: { status: 'available', detail: 'Motor instalado; se carga al lanzar una edición.' },
    ...overrides,
  })
}

export function loraFixture(overrides: Partial<LoraSummary> = {}): LoraSummary {
  return {
    id: 'lora-1',
    run_id: 'run-1',
    dataset_name: 'Acuarelas',
    base_model: 'flux2-klein-base-4b',
    base_revision: 'a3b4f4849157f664bdbc776fd7453c2783562f4d',
    base_label: 'FLUX.2 Klein Base 4B',
    engine_id: 'flux2-klein-base-4b',
    engine_installed: true,
    mode: 'edit',
    rank: 16,
    size_bytes: 66_800_000,
    license: 'Apache 2.0',
    created_at: '2026-12-07T10:00:00+00:00',
    ...overrides,
  }
}

// ---- Pronósticos (NBA matchup images).

export const pronosticoTeamsFixture: PronosticoTeamsResponse = {
  aspects: [
    { id: '16:9', label: '16:9', width: 1920, height: 1080 },
    { id: '1:1', label: '1:1', width: 1080, height: 1080 },
    { id: '3:5', label: '3:5', width: 1080, height: 1800 },
  ],
  splits: [
    { id: 'diagonal', label: 'Diagonal' },
    { id: 'zigzag', label: 'Rayo' },
    { id: 'wave', label: 'Onda' },
  ],
  teams: [
    {
      slug: 'los-angeles-lakers',
      name: 'Los Angeles Lakers',
      abbr: 'LAL',
      bg: '#552583',
      alt: '#FDB927',
      has_logo: true,
    },
    {
      slug: 'boston-celtics',
      name: 'Boston Celtics',
      abbr: 'BOS',
      bg: '#007A33',
      alt: '#BA9653',
      has_logo: true,
    },
    {
      slug: 'golden-state-warriors',
      name: 'Golden State Warriors',
      abbr: 'GSW',
      bg: '#1D428A',
      alt: '#FFC72C',
      has_logo: true,
    },
    {
      slug: 'new-orleans-pelicans',
      name: 'New Orleans Pelicans',
      abbr: 'NOP',
      bg: '#0C2340',
      alt: '#C8102E',
      has_logo: false,
    },
  ],
}

// ---- Efectos (gradient-map colour effect).

export function savedPaletteFixture(overrides: Partial<SavedPalette> = {}): SavedPalette {
  return {
    id: 'mia-1',
    name: 'Atardecer',
    colors: { shadows: '#112233', midtones: '#aa5500', highlights: '#ffeedd' },
    intensity: 0.55,
    created_at: '2026-12-16T10:00:00Z',
    ...overrides,
  }
}

export const effectPalettesFixture: EffectPalettesResponse = {
  palettes: [
    {
      id: 'ambar',
      name: 'Ámbar',
      stops: [
        { position: 0, color: '#123303' },
        { position: 0.62, color: '#da6e04' },
        { position: 1, color: '#fffdfc' },
      ],
      intensity: 0.66,
    },
    {
      id: 'indigo',
      name: 'Índigo',
      stops: [
        { position: 0, color: '#24175c' },
        { position: 0.35, color: '#865764' },
        { position: 1, color: '#e6c6a1' },
      ],
      intensity: 0.5,
    },
  ],
  custom_midpoint: 0.6,
  default_intensity: 0.7,
  default_focus_size: 0.236,
  default_focus_strength: 0.67,
}

// ---- Presets and batches (B-40).

export function presetFixture(overrides: Partial<Preset> = {}): Preset {
  return {
    id: 'preset-1',
    name: 'Portada NBA',
    angle: null,
    effect: { palette: 'ambar', colors: null, intensity: 0.66, foci: [], protect_subject: 0 },
    uses_angle_engine: false,
    estimated_seconds_per_image: 2,
    created_at: '2026-12-22T10:00:00Z',
    updated_at: '2026-12-22T10:00:00Z',
    ...overrides,
  }
}

export function batchItemFixture(overrides: Partial<BatchItem> = {}): BatchItem {
  return {
    id: 'item-1',
    position: 1,
    external_ref: 'cc-img-1',
    status: 'completed',
    step: null,
    total_steps: null,
    error_kind: null,
    error_message: null,
    input_asset_id: 'in-1',
    input_thumbnail_id: 'in-thumb-1',
    output_asset_id: 'out-1',
    output_thumbnail_id: 'out-thumb-1',
    generation_id: null,
    override: null,
    updated_at: '2026-12-22T10:01:00Z',
    ...overrides,
  }
}

export function batchFixture(overrides: Partial<Batch> = {}): Batch {
  const preset = presetFixture()
  return {
    id: 'batch-1',
    label: 'Artículo 42',
    source: 'contentcreator',
    status: 'completed',
    preset: {
      preset_id: preset.id,
      name: preset.name,
      angle: preset.angle,
      effect: preset.effect,
      uses_angle_engine: false,
      estimated_seconds_per_image: 2,
    },
    total: 1,
    done: 1,
    failed: 0,
    estimated_seconds_remaining: null,
    editor_path: '/lotes/batch-1',
    items: [batchItemFixture()],
    created_at: '2026-12-22T10:00:00Z',
    finished_at: '2026-12-22T10:01:00Z',
    ...overrides,
  }
}
