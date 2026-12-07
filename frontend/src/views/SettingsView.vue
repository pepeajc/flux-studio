<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiPanel from '@/components/ui/UiPanel.vue'
import MemoryMeter from '@/modules/system/MemoryMeter.vue'
import StoragePanel from '@/modules/system/StoragePanel.vue'
import { apiBaseUrl } from '@/services/api'
import { useSystemStore } from '@/stores/system'

const RESOURCES_REFRESH_MS = 5_000

const system = useSystemStore()

// Memory moves constantly; refresh it while this screen is open.
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  void system.loadResources()
  timer = setInterval(() => void system.loadResources(), RESOURCES_REFRESH_MS)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="page">
    <UiPanel
      title="Memoria unificada"
      description="macOS, las aplicaciones abiertas y el modelo comparten esta memoria. «Disponible» es la estimación del sistema de lo que se puede usar sin recurrir a swap. Se actualiza cada pocos segundos."
    >
      <AsyncState
        :state="system.resources"
        loading-text="Leyendo recursos del equipo…"
        @retry="system.loadResources"
      >
        <template #default="{ data }">
          <MemoryMeter :memory="data.memory" />
        </template>
      </AsyncState>
    </UiPanel>

    <UiPanel title="Equipo">
      <AsyncState
        :state="system.resources"
        loading-text="Leyendo recursos del equipo…"
        @retry="system.loadResources"
      >
        <template #default="{ data }">
          <dl class="facts">
            <dt class="muted">Chip</dt>
            <dd>{{ data.platform.chip ?? 'No detectado' }}</dd>
            <dt class="muted">Sistema</dt>
            <dd>{{ data.platform.os }} {{ data.platform.os_version }}</dd>
            <dt class="muted">Arquitectura</dt>
            <dd>
              {{ data.platform.architecture }}
              <UiBadge v-if="data.platform.apple_silicon" tone="accent">Apple Silicon</UiBadge>
            </dd>
            <dt class="muted">Python del backend</dt>
            <dd class="tabular">{{ data.platform.python_version }}</dd>
          </dl>
        </template>
      </AsyncState>
    </UiPanel>

    <StoragePanel />

    <UiPanel title="Conexión con la API">
      <template #actions>
        <UiButton :disabled="system.health.status === 'loading'" @click="system.loadHealth">
          Comprobar ahora
        </UiButton>
      </template>

      <dl class="facts">
        <dt class="muted">Dirección</dt>
        <dd>
          <code>{{ apiBaseUrl }}</code>
        </dd>
        <dt class="muted">Estado</dt>
        <dd>
          <UiBadge v-if="system.health.status === 'success'" tone="success" dot>Conectada</UiBadge>
          <UiBadge v-else-if="system.health.status === 'error'" tone="danger" dot>
            Sin conexión
          </UiBadge>
          <UiBadge v-else dot>Comprobando…</UiBadge>
        </dd>
        <template v-if="system.health.status === 'success'">
          <dt class="muted">Versión</dt>
          <dd class="tabular">
            {{ system.health.data.app_name }} {{ system.health.data.version }}, API
            {{ system.health.data.api_version }}
          </dd>
          <dt class="muted">Entorno</dt>
          <dd>{{ system.health.data.environment }}</dd>
        </template>
        <template v-if="system.health.status === 'error'">
          <dt class="muted">Motivo</dt>
          <dd>{{ system.health.error.message }}. Arranca el backend con <code>make dev</code>.</dd>
        </template>
      </dl>
    </UiPanel>
  </div>
</template>

<style scoped>
.page {
  display: grid;
  gap: var(--space-4);
  max-width: var(--content-max);
}

.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: var(--space-2) var(--space-5);
  font-size: var(--text-sm);
}

.facts dd {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}
</style>
