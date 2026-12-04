import type { HealthResponse, ModelInfo, SystemResourcesResponse } from '@/types/api'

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
