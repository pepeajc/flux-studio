import type {
  CleanupResult,
  DeletionResult,
  ErrorResponse,
  GenerationResponse,
  HealthResponse,
  HistoryPage,
  JobResponse,
  ModelsResponse,
  ServerErrorKind,
  StorageUsage,
  SystemResourcesResponse,
} from '@/types/api'

export const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
const DEFAULT_TIMEOUT_MS = 5000
const UPLOAD_TIMEOUT_MS = 60_000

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

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<T> {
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

  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError('parse', 'La respuesta de la API no es JSON válido')
  }
}

/** Normalizes anything thrown by an API call into an ApiError. */
export function toApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError('network', 'Error inesperado')
}

/** URL of a stored image. `download` makes the API send it as an attachment. */
export function assetUrl(assetId: string, download = false): string {
  return `${apiBaseUrl}/assets/${encodeURIComponent(assetId)}${download ? '?download=true' : ''}`
}

export function jobEventsUrl(jobId: string): string {
  return `${apiBaseUrl}/jobs/${encodeURIComponent(jobId)}/events`
}

export const api = {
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
}
