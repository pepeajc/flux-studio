import type {
  AssetInfo,
  Batch,
  BatchItem,
  BatchPage,
  Preset,
  PresetInput,
  Treatment,
  CleanupResult,
  DatasetCreatePayload,
  DatasetItemResponse,
  DatasetItemsPage,
  DatasetPage,
  DatasetResponse,
  DeletionResult,
  ErrorResponse,
  ExportResult,
  GenerationResponse,
  HealthResponse,
  HistoryPage,
  JobResponse,
  LoraSummary,
  ModelsResponse,
  EffectFocusSuggestion,
  EffectPalettesResponse,
  EffectBatchPayload,
  EffectRenderPayload,
  SavedPalette,
  SavedPaletteInput,
  PronosticoBatch,
  PronosticoBatchPayload,
  PronosticoRenderPayload,
  PronosticoTeamsResponse,
  ServerErrorKind,
  StorageUsage,
  SystemResourcesResponse,
  TrainableBaseInfo,
  TrainingCreatePayload,
  TrainingPage,
  TrainingResponse,
} from '@/types/api'

export const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
const DEFAULT_TIMEOUT_MS = 5000
const UPLOAD_TIMEOUT_MS = 60_000
const RENDER_TIMEOUT_MS = 30_000
/** A batch renders up to 30 photos in one request. */
const BATCH_TIMEOUT_MS = 300_000

export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL).replace(
  /\/+$/,
  '',
)

/** Why a request failed, so the UI can show an actionable message. */
export type ApiErrorKind = 'network' | 'timeout' | 'http' | 'parse'

export class ApiError extends Error {
  constructor(
    readonly kind: ApiErrorKind,
    message: string,
    readonly status?: number,
    /** Domain error kind from the `{error: {kind, message}}` body, when the API sent one. */
    readonly serverKind?: ServerErrorKind,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

function isErrorResponse(body: unknown): body is ErrorResponse {
  const error = (body as Partial<ErrorResponse> | null)?.error
  return typeof error?.kind === 'string' && typeof error.message === 'string'
}

async function send(
  path: string,
  init: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...init.headers },
      signal: init.signal ?? AbortSignal.timeout(timeoutMs),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new ApiError('timeout', `La API no respondió en ${timeoutMs / 1000} s`)
    }
    throw new ApiError('network', `No se pudo conectar con la API en ${apiBaseUrl}`)
  }

  if (!response.ok) {
    // Domain errors carry a readable message; prefer it over the bare status.
    const body: unknown = await response.json().catch(() => null)
    if (isErrorResponse(body)) {
      throw new ApiError('http', body.error.message, response.status, body.error.kind)
    }
    throw new ApiError('http', `La API respondió ${response.status}`, response.status)
  }

  return response
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<T> {
  const response = await send(path, init, timeoutMs)
  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError('parse', 'La respuesta de la API no es JSON válido')
  }
}

async function requestBlob(
  path: string,
  init: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<Blob> {
  const response = await send(
    path,
    { ...init, headers: { Accept: 'image/png', ...init.headers } },
    timeoutMs,
  )
  return response.blob()
}

/** Normalizes anything thrown by an API call into an ApiError. */
export function toApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError('network', 'Error inesperado')
}

/** URL of a stored image. `download` makes the API send it as an attachment. */
export function assetUrl(assetId: string, download = false): string {
  return `${apiBaseUrl}/assets/${encodeURIComponent(assetId)}${download ? '?download=true' : ''}`
}

/** Downloads a stored image as a `File`, to feed it back to the editor (B-13). */
export async function fetchAssetFile(asset: AssetInfo): Promise<File> {
  let response: Response
  try {
    response = await fetch(assetUrl(asset.id), { signal: AbortSignal.timeout(UPLOAD_TIMEOUT_MS) })
  } catch {
    throw new ApiError('network', `No se pudo descargar la imagen desde ${apiBaseUrl}`)
  }
  if (!response.ok) {
    throw new ApiError(
      'http',
      `No se pudo leer la imagen (la API respondió ${response.status})`,
      response.status,
    )
  }
  const blob = await response.blob()
  return new File([blob], asset.filename, { type: asset.mime_type })
}

export function jobEventsUrl(jobId: string): string {
  return `${apiBaseUrl}/jobs/${encodeURIComponent(jobId)}/events`
}

/** Normalized team logo, for the matchup pickers (pronósticos). */
export function pronosticoLogoUrl(slug: string): string {
  return `${apiBaseUrl}/pronosticos/logos/${encodeURIComponent(slug)}`
}

export const api = {
  fetchAssetFile,
  getHealth: () => request<HealthResponse>('/health'),
  getSystemResources: () => request<SystemResourcesResponse>('/system/resources'),
  getModels: () => request<ModelsResponse>('/models'),

  /** Queues an edit. Follow the job with `jobEventsUrl(result.job.id)`. */
  createGeneration: (form: FormData) =>
    request<GenerationResponse>('/generations', { method: 'POST', body: form }, UPLOAD_TIMEOUT_MS),
  getJob: (jobId: string) => request<JobResponse>(`/jobs/${encodeURIComponent(jobId)}`),
  cancelJob: (jobId: string) =>
    request<JobResponse>(`/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' }),

  getHistory: (limit: number, offset: number) =>
    request<HistoryPage>(`/history?limit=${limit}&offset=${offset}`),
  getHistoryItem: (generationId: string) =>
    request<GenerationResponse>(`/history/${encodeURIComponent(generationId)}`),

  /** Deletes one generation (job + files). Refused with 409 while its job is not finished. */
  deleteHistoryItem: (generationId: string) =>
    request<DeletionResult>(`/history/${encodeURIComponent(generationId)}`, { method: 'DELETE' }),
  /** Deletes every finished generation. Refused with 409 while anything is queued or running. */
  clearHistory: () => request<DeletionResult>('/history', { method: 'DELETE' }),

  /** Disk usage of the storage directory, with its unreferenced content (B-04). */
  getStorageUsage: () => request<StorageUsage>('/maintenance/storage'),
  /** Deletes orphan files (no asset row) and unreferenced assets. Refused with 409 while jobs run. */
  cleanupStorage: () => request<CleanupResult>('/maintenance/cleanup', { method: 'POST' }),

  getDatasets: (limit: number, offset: number) =>
    request<DatasetPage>(`/datasets?limit=${limit}&offset=${offset}`),
  createDataset: (body: DatasetCreatePayload) =>
    request<DatasetResponse>('/datasets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  getDataset: (datasetId: string) =>
    request<DatasetResponse>(`/datasets/${encodeURIComponent(datasetId)}`),
  /** Deletes the dataset with its items, files and export. Refused with 409 while a training uses it. */
  deleteDataset: (datasetId: string) =>
    request<DeletionResult>(`/datasets/${encodeURIComponent(datasetId)}`, { method: 'DELETE' }),
  getDatasetItems: (datasetId: string, limit: number, offset: number) =>
    request<DatasetItemsPage>(
      `/datasets/${encodeURIComponent(datasetId)}/items?limit=${limit}&offset=${offset}`,
    ),
  /** Adds an image (multipart: `image`, `caption` and `context` in edit datasets). */
  addDatasetItem: (datasetId: string, form: FormData) =>
    request<DatasetItemResponse>(
      `/datasets/${encodeURIComponent(datasetId)}/items`,
      { method: 'POST', body: form },
      UPLOAD_TIMEOUT_MS,
    ),
  deleteDatasetItem: (datasetId: string, itemId: string) =>
    request<DeletionResult>(
      `/datasets/${encodeURIComponent(datasetId)}/items/${encodeURIComponent(itemId)}`,
      { method: 'DELETE' },
    ),
  /** Writes the mflux training layout under storage/dataset_exports/{id}/. */
  exportDataset: (datasetId: string) =>
    request<ExportResult>(`/datasets/${encodeURIComponent(datasetId)}/export`, { method: 'POST' }),

  /** Bases `mflux-train` can fine-tune, with their verified HF revision. */
  getTrainableBases: () => request<TrainableBaseInfo[]>('/trainings/bases'),
  getTrainings: (limit: number, offset: number) =>
    request<TrainingPage>(`/trainings?limit=${limit}&offset=${offset}`),
  getTraining: (runId: string) =>
    request<TrainingResponse>(`/trainings/${encodeURIComponent(runId)}`),
  /** Queues a run; follow it with `jobEventsUrl(result.job.id)`. */
  createTraining: (body: TrainingCreatePayload) =>
    request<TrainingResponse>('/trainings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  /** Continues a finished run from its latest checkpoint as a new run (same recipe). */
  resumeTraining: (runId: string) =>
    request<TrainingResponse>(`/trainings/${encodeURIComponent(runId)}/resume`, { method: 'POST' }),
  /** Deletes one run with its adapter, config and checkpoints. 409 while the job is unfinished. */
  deleteTraining: (runId: string) =>
    request<DeletionResult>(`/trainings/${encodeURIComponent(runId)}`, { method: 'DELETE' }),

  getLoras: () => request<LoraSummary[]>('/loras'),

  /** Teams and output formats of the matchup image generator (pronósticos). */
  getPronosticoTeams: () => request<PronosticoTeamsResponse>('/pronosticos/teams'),
  /** Renders one matchup as PNG. Nothing is persisted: the client keeps the bytes. */
  renderPronostico: (payload: PronosticoRenderPayload) =>
    requestBlob(
      '/pronosticos/render',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
      RENDER_TIMEOUT_MS,
    ),

  /** Starts rendering every pair of the chosen teams into a ZIP; poll `getPronosticoBatch`. */
  startPronosticoBatch: (payload: PronosticoBatchPayload) =>
    request<PronosticoBatch>('/pronosticos/batch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getPronosticoBatch: (batchId: string) =>
    request<PronosticoBatch>(`/pronosticos/batch/${encodeURIComponent(batchId)}`),
  /** Cancels a running batch, or throws away a finished one. */
  discardPronosticoBatch: async (batchId: string) => {
    await send(`/pronosticos/batch/${encodeURIComponent(batchId)}`, { method: 'DELETE' })
  },
  downloadPronosticoBatch: (batchId: string) =>
    requestBlob(
      `/pronosticos/batch/${encodeURIComponent(batchId)}/download`,
      { headers: { Accept: 'application/zip' } },
      BATCH_TIMEOUT_MS,
    ),

  /** Ready-made palettes of the gradient-map colour effect (Efectos). */
  getSavedPalettes: () => request<SavedPalette[]>('/effects/saved-palettes'),
  createSavedPalette: (body: SavedPaletteInput) =>
    request<SavedPalette>('/effects/saved-palettes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  deleteSavedPalette: async (paletteId: string) => {
    await send(`/effects/saved-palettes/${encodeURIComponent(paletteId)}`, { method: 'DELETE' })
  },
  getEffectPalettes: () => request<EffectPalettesResponse>('/effects/palettes'),
  /** Applies the effect to a photo and returns the PNG. Nothing is persisted. */
  renderEffect: (payload: EffectRenderPayload) => {
    const form = new FormData()
    form.append('image', payload.image)
    form.append('intensity', String(payload.intensity))
    if (payload.colors) {
      form.append('shadows', payload.colors.shadows)
      form.append('midtones', payload.colors.midtones)
      form.append('highlights', payload.colors.highlights)
    } else if (payload.palette) {
      form.append('palette', payload.palette)
    }
    if (payload.foci && payload.foci.length > 0) {
      form.append('foci', JSON.stringify(payload.foci))
    }
    if (payload.protect_subject) form.append('protect_subject', String(payload.protect_subject))
    return requestBlob('/effects/render', { method: 'POST', body: form }, RENDER_TIMEOUT_MS)
  },
  /**
   * Applies one effect to several photos and returns a ZIP of PNGs. A spotlight carries no
   * position: the backend puts it on each photo's main face.
   */
  renderEffectBatch: (payload: EffectBatchPayload) => {
    const form = new FormData()
    for (const image of payload.images) form.append('images', image)
    form.append('intensity', String(payload.intensity))
    if (payload.colors) {
      form.append('shadows', payload.colors.shadows)
      form.append('midtones', payload.colors.midtones)
      form.append('highlights', payload.colors.highlights)
    } else if (payload.palette) {
      form.append('palette', payload.palette)
    }
    if (payload.spotlight) form.append('foci', JSON.stringify([payload.spotlight]))
    if (payload.protect_subject) form.append('protect_subject', String(payload.protect_subject))
    return requestBlob(
      '/effects/render-batch',
      { method: 'POST', body: form, headers: { Accept: 'application/zip' } },
      BATCH_TIMEOUT_MS,
    )
  },
  /** Default spotlight position: the main character's face, else the centre of the action. */
  suggestEffectFocus: (image: Blob) => {
    const form = new FormData()
    form.append('image', image)
    return request<EffectFocusSuggestion>('/effects/focus', { method: 'POST', body: form })
  },

  /** Saved presets (`angle?` + `effect?`), by name (B-40). */
  getPresets: () => request<Preset[]>('/presets'),
  createPreset: (body: PresetInput) =>
    request<Preset>('/presets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  /** Replaces a preset; batches already created keep their copy. */
  updatePreset: (presetId: string, body: PresetInput) =>
    request<Preset>(`/presets/${encodeURIComponent(presetId)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  deletePreset: async (presetId: string) => {
    await send(`/presets/${encodeURIComponent(presetId)}`, { method: 'DELETE' })
  },

  getBatches: (limit: number, offset: number) =>
    request<BatchPage>(`/batches?limit=${limit}&offset=${offset}`),
  getBatch: (batchId: string) => request<Batch>(`/batches/${encodeURIComponent(batchId)}`),
  /** Queues every image with a copy of the preset; `refs` pairs each image with its id. */
  createBatch: (payload: { presetId: string; images: File[]; refs: string[]; label?: string }) => {
    const form = new FormData()
    form.append('preset_id', payload.presetId)
    for (const image of payload.images) form.append('images', image)
    form.append('refs', JSON.stringify(payload.refs))
    if (payload.label) form.append('label', payload.label)
    form.append('source', 'flux-studio')
    return request<Batch>('/batches', { method: 'POST', body: form }, BATCH_TIMEOUT_MS)
  },
  /** Cancels the queued images; the running one stops at its next checkpoint. */
  cancelBatch: (batchId: string) =>
    request<Batch>(`/batches/${encodeURIComponent(batchId)}/cancel`, { method: 'POST' }),
  /** Runs one image again: with `override` for it only, or with the batch's preset (null). */
  rerunBatchItem: (batchId: string, itemId: string, override: Treatment | null) =>
    request<BatchItem>(
      `/batches/${encodeURIComponent(batchId)}/items/${encodeURIComponent(itemId)}/rerun`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(override ?? {}),
      },
    ),
  /** Deletes the batch with its files. Refused with 409 while it runs. */
  deleteBatch: (batchId: string) =>
    request<DeletionResult>(`/batches/${encodeURIComponent(batchId)}`, { method: 'DELETE' }),
}
