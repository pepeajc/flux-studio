<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api, apiBaseUrl, ApiError } from '@/services/api'
import type { HealthResponse } from '@/types/api'

type ConnectionState =
  | { status: 'loading' }
  | { status: 'connected'; health: HealthResponse }
  | { status: 'error'; message: string }

const state = ref<ConnectionState>({ status: 'loading' })

async function checkHealth() {
  state.value = { status: 'loading' }
  try {
    state.value = { status: 'connected', health: await api.getHealth() }
  } catch (error) {
    const message = error instanceof ApiError ? error.message : 'Error inesperado'
    state.value = { status: 'error', message }
  }
}

onMounted(checkHealth)
</script>

<template>
  <section class="diagnostics">
    <h1>Diagnóstico</h1>
    <p class="muted">
      API: <code>{{ apiBaseUrl }}</code>
    </p>

    <div class="card" :data-status="state.status" role="status" aria-live="polite">
      <template v-if="state.status === 'loading'">
        <p><span class="dot" /> Comprobando conexión…</p>
      </template>

      <template v-else-if="state.status === 'connected'">
        <p><span class="dot" /> Conectado</p>
        <dl>
          <dt>Aplicación</dt>
          <dd>{{ state.health.app_name }} {{ state.health.version }}</dd>
          <dt>API</dt>
          <dd>{{ state.health.api_version }}</dd>
          <dt>Entorno</dt>
          <dd>{{ state.health.environment }}</dd>
        </dl>
      </template>

      <template v-else>
        <p><span class="dot" /> Sin conexión</p>
        <p class="muted">{{ state.message }}</p>
        <p class="muted">¿Está arrancado el backend? Ejecuta <code>make dev</code> en la raíz.</p>
      </template>
    </div>

    <button type="button" :disabled="state.status === 'loading'" @click="checkHealth">
      Reintentar
    </button>
  </section>
</template>

<style scoped>
.diagnostics {
  display: grid;
  gap: var(--space-4);
  max-width: 32rem;
}

.card {
  padding: var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-surface);
}

.dot {
  display: inline-block;
  width: 0.6rem;
  height: 0.6rem;
  margin-right: var(--space-2);
  border-radius: 50%;
  background: var(--color-muted);
}

[data-status='connected'] .dot {
  background: var(--color-success);
}

[data-status='error'] .dot {
  background: var(--color-danger);
}

dl {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: var(--space-1) var(--space-4);
  margin: var(--space-3) 0 0;
}

dt {
  color: var(--color-muted);
}

dd {
  margin: 0;
}

button {
  justify-self: start;
}
</style>
