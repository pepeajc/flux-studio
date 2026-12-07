import type { BadgeTone } from '@/components/ui/UiBadge.vue'
import type { GenerationResponse } from '@/types/api'
import { formatDateTime } from '@/utils/format'

/** One status per history entry, from its job (interrupted reads differently from failed). */
export function historyStatus(item: GenerationResponse): { label: string; tone: BadgeTone } {
  const { status, error } = item.job
  if (status === 'completed') return { label: 'Completada', tone: 'success' }
  if (status === 'cancelled') return { label: 'Cancelada', tone: 'neutral' }
  if (status === 'failed') {
    return error?.kind === 'interrupted'
      ? { label: 'Interrumpida', tone: 'warning' }
      : { label: 'Falló', tone: 'danger' }
  }
  return { label: 'En curso', tone: 'accent' }
}

export function formatDate(iso: string): string {
  return formatDateTime(iso)
}
