import { createApiEngine } from './apiEngine'
import type { GenerationEngine } from './types'

/**
 * Engine the Editor runs edits with. Always the API since phase 3; the backend decides which
 * provider runs (including its development-only simulated one) and says so in GET /models.
 */
export function getGenerationEngine(): GenerationEngine {
  return createApiEngine()
}

export * from './types'
