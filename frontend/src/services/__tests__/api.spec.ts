import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, apiBaseUrl, ApiError } from '../api'
import type { HealthResponse } from '@/types/api'

const health: HealthResponse = {
  status: 'ok',
  app_name: 'Flux Studio',
  version: '0.1.0',
  api_version: 'v1',
  environment: 'development',
}

function mockFetch(impl: () => Promise<Response>) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(impl)
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('api.getHealth', () => {
  it('calls /health on the configured base URL and returns the payload', async () => {
    const fetchSpy = mockFetch(async () => Response.json(health))

    await expect(api.getHealth()).resolves.toEqual(health)
    expect(fetchSpy).toHaveBeenCalledWith(`${apiBaseUrl}/health`, expect.any(Object))
  })

  it('throws a network ApiError when the API is unreachable', async () => {
    mockFetch(async () => {
      throw new TypeError('Failed to fetch')
    })

    await expect(api.getHealth()).rejects.toMatchObject({ kind: 'network' })
  })

  it('throws a timeout ApiError when the request times out', async () => {
    mockFetch(async () => {
      throw new DOMException('timed out', 'TimeoutError')
    })

    await expect(api.getHealth()).rejects.toMatchObject({ kind: 'timeout' })
  })

  it('throws an http ApiError with the status on non-2xx responses', async () => {
    mockFetch(async () => new Response('boom', { status: 503 }))

    const error = await api.getHealth().catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ kind: 'http', status: 503 })
  })

  it('throws a parse ApiError when the body is not JSON', async () => {
    mockFetch(async () => new Response('not json', { status: 200 }))

    await expect(api.getHealth()).rejects.toMatchObject({ kind: 'parse' })
  })
})

describe('api endpoints', () => {
  it.each([
    ['getSystemResources', '/system/resources'],
    ['getModels', '/models'],
  ] as const)('%s calls %s', async (method, path) => {
    const fetchSpy = mockFetch(async () => Response.json({}))

    await api[method]()

    expect(fetchSpy).toHaveBeenCalledWith(`${apiBaseUrl}${path}`, expect.any(Object))
  })
})
