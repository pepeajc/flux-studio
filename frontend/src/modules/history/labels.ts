import type { BadgeTone } from '@/components/ui/UiBadge.vue'
import type { GenerationResponse } from '@/types/api'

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

const dateFormat = new Intl.DateTimeFormat('es-ES', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso))
}
