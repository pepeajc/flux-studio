<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiPanel from '@/components/ui/UiPanel.vue'
import { useRemote } from '@/composables/useRemote'
import { api, toApiError } from '@/services/api'
import type { CleanupResult } from '@/types/api'
import { formatBytes } from '@/utils/format'

/** Storage usage and orphan cleanup (B-04). No automatic retention: cleanup is manual. */
const usage = useRemote(() => api.getStorageUsage())
// Top-level binding so the ref auto-unwraps in the template (`:state="usage.state"` wouldn't).
const state = usage.state

const confirming = ref(false)
const cleaning = ref(false)
const cleaned = ref<CleanupResult | null>(null)
const cleanupError = ref<string | null>(null)

const orphanCount = computed(() => {
  if (usage.state.value.status !== 'success') return 0
  const data = usage.state.value.data
  return data.orphan_files + data.unreferenced_assets
})
const hasOrphans = computed(() => orphanCount.value > 0)

async function clean() {
  confirming.value = false
  cleaning.value = true
  cleanupError.value = null
  try {
    cleaned.value = await api.cleanupStorage()
    await usage.load()
  } catch (error) {
    cleanupError.value = toApiError(error).message
  } finally {
    cleaning.value = false
  }
}

onMounted(() => void usage.load())
</script>

<template>
  <UiPanel
    title="Almacenamiento"
    description="Imágenes, miniaturas y base de datos en storage/. Nada se borra solo: las ediciones se eliminan desde el historial y los archivos sin uso, aquí."
  >
    <template #actions>
      <UiButton v-if="!confirming" :disabled="!hasOrphans || cleaning" @click="confirming = true">
        Limpiar archivos sin uso
      </UiButton>
      <template v-else>
        <span>¿Borrar {{ orphanCount }} archivo(s)?</span>
        <UiButton variant="ghost" class="danger" :disabled="cleaning" @click="clean">
          {{ cleaning ? 'Limpiando…' : 'Sí, limpiar' }}
        </UiButton>
        <UiButton variant="ghost" @click="confirming = false">No</UiButton>
      </template>
    </template>

    <p v-if="cleaned" class="result">
      <UiBadge tone="success" dot>
        Liberados {{ formatBytes(cleaned.freed_bytes) }} ({{ cleaned.deleted_files }} archivos,
        {{ cleaned.deleted_assets }} registros)
      </UiBadge>
    </p>
    <p v-if="cleanupError" class="result" role="alert">
      <UiBadge tone="danger" dot>{{ cleanupError }}</UiBadge>
    </p>

    <AsyncState :state="state" loading-text="Midiendo almacenamiento…" @retry="usage.load">
      <template #default="{ data }">
        <dl class="facts">
          <dt class="muted">Espacio usado</dt>
          <dd class="tabular">{{ formatBytes(data.total_bytes) }}</dd>
          <dt class="muted">Archivos sin registro</dt>
          <dd class="tabular">{{ data.orphan_files }} ({{ formatBytes(data.orphan_bytes) }})</dd>
          <dt class="muted">Registros sin edición</dt>
          <dd class="tabular">
            {{ data.unreferenced_assets }} ({{ formatBytes(data.unreferenced_bytes) }})
          </dd>
        </dl>
      </template>
    </AsyncState>
  </UiPanel>
</template>

<style scoped>
.result {
  font-size: var(--text-sm);
}

.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: var(--space-2) var(--space-5);
  font-size: var(--text-sm);
}
</style>
