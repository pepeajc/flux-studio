<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import UiBadge, { type BadgeTone } from '@/components/ui/UiBadge.vue'
import { useModelsStore } from '@/stores/models'
import { useSystemStore } from '@/stores/system'

const system = useSystemStore()
const models = useModelsStore()

/** What the top bar says about the engine: API reachability first, then the loaded model. */
const status = computed<{ tone: BadgeTone; label: string; title: string }>(() => {
  const health = system.health
  if (health.status === 'idle' || health.status === 'loading') {
    return { tone: 'neutral', label: 'Conectando…', title: 'Comprobando la API' }
  }
  if (health.status === 'error') {
    return { tone: 'danger', label: 'API sin conexión', title: health.error.message }
  }
  if (models.activeModel) {
    return { tone: 'success', label: models.activeModel.name, title: 'Modelo cargado' }
  }
  return {
    tone: 'warning',
    label: 'Sin modelo cargado',
    title: 'La API responde, pero no hay ningún modelo cargado',
  }
})
</script>

<template>
  <RouterLink to="/models" class="engine-status" :title="status.title">
    <UiBadge :tone="status.tone" dot>{{ status.label }}</UiBadge>
  </RouterLink>
</template>

<style scoped>
.engine-status {
  display: inline-flex;
  text-decoration: none;
}
</style>
