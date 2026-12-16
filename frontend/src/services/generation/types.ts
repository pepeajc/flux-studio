// Contract between the Editor and whatever runs an edit (ADR 0005, ADR 0006).
// Since phase 3 the only implementation is apiEngine.ts (POST /generations + SSE). The backend
// decides which provider runs, including the development-only simulated one.

import type { ModelPreference } from '@/modules/editor/engineResolution'
import type { GenerationParameters } from '@/modules/editor/parameters'
import type { CameraAngle, GenerationEffect, JobStatus } from '@/types/api'

export type { JobStatus }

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
  /** Longest side of the working copy; the backend stores the original untouched (ADR 0014). */
  maxInputSide?: number
  /** LoRA adapter to apply; its base decides the engine (ADR 0011). */
  lora?: { adapterId: string; scale: number }
  /** Camera angle; only with the `angles` preference (ADR 0013). */
  angle?: CameraAngle
  /** Colour effect applied to the result, with any engine. */
  effect?: GenerationEffect
}

export interface GenerationResult {
  generationId: string
  /** Displayable image URL (served by the API). */
  imageUrl: string
  /** Same image, sent as an attachment with its suggested filename. */
  downloadUrl: string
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
  | 'not_installed'
  | 'out_of_memory'
  | 'license'
  | 'auth'
  | 'quota'
  | 'content'
  | 'invalid_input'
  | 'inference'
  | 'cancelled'
  | 'interrupted'
  | 'connection'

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
  /** Rejects with EngineError. Aborting `signal` asks the engine to cancel; it then rejects
   *  with kind `cancelled` once the cancellation is confirmed. */
  run(
    request: GenerationRequest,
    onProgress: (progress: JobProgress) => void,
    signal: AbortSignal,
  ): Promise<GenerationResult>
}
