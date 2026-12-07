import type { BadgeTone } from '@/components/ui/UiBadge.vue'
import type { DatasetMode, JobStatus, TrainingResponse } from '@/types/api'

/** Human label for what a dataset (and its LoRA) is for. */
export const modeLabel: Record<DatasetMode, string> = {
  txt2img: 'Texto a imagen',
  edit: 'Edición',
}

/** Queued or in progress (the model may be loading or the result saving, not just stepping). */
const ACTIVE_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  'queued',
  'preparing',
  'loading_model',
  'running',
  'saving',
])

export function jobIsActive(status: JobStatus): boolean {
  return ACTIVE_JOB_STATUSES.has(status)
}

/** One status per training run, from its job (interrupted reads differently from failed). */
export function trainingStatus(run: TrainingResponse): { label: string; tone: BadgeTone } {
  const { status, error } = run.job
  if (status === 'completed') return { label: 'Completado', tone: 'success' }
  if (status === 'cancelled') return { label: 'Cancelado', tone: 'neutral' }
  if (status === 'failed') {
    return error?.kind === 'interrupted'
      ? { label: 'Interrumpido', tone: 'warning' }
      : { label: 'Falló', tone: 'danger' }
  }
  if (status === 'queued') return { label: 'En cola', tone: 'accent' }
  if (status === 'preparing') return { label: 'Preparando', tone: 'accent' }
  if (status === 'loading_model') return { label: 'Cargando el modelo', tone: 'accent' }
  if (status === 'saving') return { label: 'Guardando', tone: 'accent' }
  return { label: 'Entrenando', tone: 'accent' }
}

/** "paso 12/100" only while the backend reports steps; null otherwise (no invented progress). */
export function progressLabel(run: TrainingResponse): string | null {
  const { status, step, total_steps } = run.job
  if (status !== 'running' || step === null || total_steps === null) return null
  return `paso ${step}/${total_steps}`
}

const numberFormat = new Intl.NumberFormat('es-ES')

export function formatNumber(value: number): string {
  return numberFormat.format(value)
}
