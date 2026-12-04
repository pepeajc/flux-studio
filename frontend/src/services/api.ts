import type { HealthResponse, ModelsResponse, SystemResourcesResponse } from '@/types/api'

export const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
const DEFAULT_TIMEOUT_MS = 5000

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
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...init.headers },
      signal: init.signal ?? AbortSignal.timeout(DEFAULT_TIMEOUT_MS),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new ApiError('timeout', `La API no respondió en ${DEFAULT_TIMEOUT_MS / 1000} s`)
    }
    throw new ApiError('network', `No se pudo conectar con la API en ${apiBaseUrl}`)
  }

  if (!response.ok) {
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

export const api = {
  getHealth: () => request<HealthResponse>('/health'),
  getSystemResources: () => request<SystemResourcesResponse>('/system/resources'),
  getModels: () => request<ModelsResponse>('/models'),
}
