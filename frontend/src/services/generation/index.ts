import { createMockEngine } from './mockEngine'
import type { GenerationEngine } from './types'

/**
 * The simulated engine exists only in development, and can be turned off with
 * VITE_ENABLE_MOCK_ENGINE=false to see the editor exactly as it behaves without engines.
 */
export function isMockEngineEnabled(
  env: { DEV: boolean; VITE_ENABLE_MOCK_ENGINE?: string } = import.meta.env,
): boolean {
  return env.DEV && env.VITE_ENABLE_MOCK_ENGINE !== 'false'
}

/** Engine the Editor runs edits with, or null when none is available (phase 3 adds the API). */
export function getGenerationEngine(): GenerationEngine | null {
  // Checked inline so production builds drop the mock entirely (import.meta.env.DEV is a
  // compile-time constant; going through isMockEngineEnabled alone would keep it bundled).
  if (!import.meta.env.DEV) return null
  return isMockEngineEnabled() ? createMockEngine() : null
}

export * from './types'
