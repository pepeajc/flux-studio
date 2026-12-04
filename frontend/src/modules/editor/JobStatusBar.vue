<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import UiButton from '@/components/ui/UiButton.vue'
import { useEditorStore } from '@/stores/editor'
import { errorHint, formatDuration, jobStatusLabel } from './labels'

const editor = useEditorStore()

/** Fraction done, only when the engine reports real steps (plan §8: never invent progress). */
const stepProgress = computed(() => {
  // Steps only describe the denoising phase; later phases keep the last step but it no longer
  // means progress.
  if (editor.job.status !== 'active' || editor.job.progress.status !== 'running') return null
  const { step, totalSteps } = editor.job.progress
  return step !== undefined && totalSteps ? { step, totalSteps } : null
})
</script>

<template>
  <footer class="status-bar" aria-live="polite">
    <template v-if="editor.job.status === 'active'">
      <span class="spinner" aria-hidden="true" />
      <span class="state">{{ jobStatusLabel[editor.job.progress.status] }}</span>
      <template v-if="stepProgress">
        <progress
          :value="stepProgress.step"
          :max="stepProgress.totalSteps"
          aria-label="Progreso de la edición"
        />
        <span class="muted tabular">
          Paso {{ stepProgress.step }} de {{ stepProgress.totalSteps }}
        </span>
      </template>
      <span class="spacer" />
      <UiButton @click="editor.cancel">Cancelar</UiButton>
    </template>

    <template v-else-if="editor.job.status === 'completed'">
      <span class="dot success" aria-hidden="true" />
      <span class="state">
        Editada en {{ formatDuration(editor.job.result.durationMs) }} con
        {{ editor.job.result.engineName }}, semilla
        <span class="tabular">{{ editor.job.result.seed }}</span
        >.
      </span>
      <span class="spacer" />
      <RouterLink class="history-link" :to="`/history/${editor.job.result.generationId}`">
        Ver en Historial
      </RouterLink>
      <!-- The API sends it as an attachment with its name ("foto-editada.png"). -->
      <a class="download" :href="editor.job.result.downloadUrl" download> Descargar resultado </a>
    </template>

    <template v-else-if="editor.job.status === 'failed'">
      <span class="dot danger" aria-hidden="true" />
      <span class="state" role="alert">
        {{ editor.job.error.message }}
        <span class="muted">{{ errorHint[editor.job.error.kind] }}</span>
      </span>
      <span class="spacer" />
      <UiButton :disabled="editor.blockReason !== null" @click="editor.run">Reintentar</UiButton>
    </template>

    <template v-else-if="editor.job.status === 'cancelled'">
      <span class="dot" aria-hidden="true" />
      <span class="state muted">Edición cancelada. La imagen original no ha cambiado.</span>
    </template>

    <span v-else class="muted">
      Carga una imagen, describe el cambio y pulsa «Editar imagen».
    </span>
  </footer>
</template>

<style scoped>
.status-bar {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 3rem;
  padding: var(--space-2) var(--space-4);
  border-top: 1px solid var(--color-line);
  background: var(--color-panel);
  font-size: var(--text-sm);
}

.state {
  min-width: 0;
}

.spacer {
  flex: 1;
}

progress {
  width: 10rem;
  height: 0.375rem;
  appearance: none;
  border: 0;
  border-radius: 999px;
  background: var(--color-line);
  overflow: hidden;
}

progress::-webkit-progress-bar {
  background: var(--color-line);
}

progress::-webkit-progress-value {
  background: var(--color-accent);
}

progress::-moz-progress-bar {
  background: var(--color-accent);
}

.dot {
  flex: none;
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 50%;
  background: var(--color-text-muted);
}

.dot.success {
  background: var(--color-success);
}

.dot.danger {
  background: var(--color-danger);
}

.spinner {
  flex: none;
  width: 0.875rem;
  height: 0.875rem;
  border: 2px solid var(--color-line);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 800ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.history-link {
  color: var(--color-text-muted);
  text-decoration: none;
}

.history-link:hover {
  color: var(--color-text);
}

.download {
  display: inline-flex;
  align-items: center;
  height: 2rem;
  padding: 0 var(--space-3);
  border-radius: var(--radius-control);
  background: var(--color-accent);
  color: var(--color-accent-contrast);
  font-weight: 500;
  text-decoration: none;
}
</style>
