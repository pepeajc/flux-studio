import {
  EngineError,
  type GenerationRequest,
  type GenerationResult,
  type JobProgress,
} from '@/services/generation'
import type {
  AssetInfo,
  GenerationResponse,
  HealthResponse,
  JobResponse,
  ModelInfo,
  SystemResourcesResponse,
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

export function modelFixture(overrides: Partial<ModelInfo> = {}): ModelInfo {
  return {
    id: 'flux1-kontext-dev',
    name: 'FLUX.1 Kontext [dev]',
    family: 'flux1',
    profile: 'quality',
    variant: 'dev',
    source: null,
    license: null,
    estimated_memory_bytes: null,
    target_capabilities: ['image_edit'],
    verification: 'unverified',
    notes: 'Candidato para QUALITY.',
    runtime: { status: 'not_installed', detail: 'Todavía no hay un motor implementado.' },
    ...overrides,
  }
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
