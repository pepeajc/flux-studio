// Contract between the Editor and whatever runs an edit.
//
// Phase 2 ships a development-only mock (mockEngine.ts). Phase 3 replaces it with an
// implementation backed by POST /generations + SSE on /jobs/{id}/events. The shapes below
// follow docs/FLUX_STUDIO_PLAN.md §5 so that swap does not touch the UI.

import type { ModelPreference } from '@/modules/editor/engineResolution'
import type { GenerationParameters } from '@/modules/editor/parameters'

/** Job states from the plan (§5). Terminal: completed, failed, cancelled. */
export type JobStatus =
  | 'queued'
  | 'preparing'
  | 'loading_model'
  | 'running'
  | 'saving'
  | 'completed'
  | 'failed'
  | 'cancelled'

export const TERMINAL_JOB_STATUSES: readonly JobStatus[] = ['completed', 'failed', 'cancelled']

export interface JobProgress {
  status: JobStatus
  /** Only set when the engine reports real steps. The UI never invents a percentage. */
  step?: number
  totalSteps?: number
}

export interface GenerationRequest {
  image: File
  prompt: string
  modelPreference: ModelPreference
  parameters: GenerationParameters
}

export interface GenerationResult {
  image: Blob
  /** The engine that actually ran, which may differ from what was requested (Auto). */
  engineId: string
  engineName: string
  simulated: boolean
  /** Seed actually used, so a random-seed edit can be reproduced. */
  seed: number
  durationMs: number
}

/** Error kinds the UI must tell apart (plan §8): each one needs a different fix. */
export type EngineErrorKind =
  'not_installed' | 'out_of_memory' | 'license' | 'invalid_input' | 'inference' | 'cancelled'

/**
 * `message` says what happened; the UI adds how to fix it from the kind (modules/editor/labels.ts),
 * so engines must not repeat the fix in the message.
 */
export class EngineError extends Error {
  constructor(
    readonly kind: EngineErrorKind,
    message: string,
  ) {
    super(message)
    this.name = 'EngineError'
  }
}

export interface GenerationEngine {
  readonly id: string
  readonly name: string
  readonly simulated: boolean
  /** Rejects with EngineError. Aborting `signal` rejects with kind `cancelled`. */
  run(
    request: GenerationRequest,
    onProgress: (progress: JobProgress) => void,
    signal: AbortSignal,
  ): Promise<GenerationResult>
}
