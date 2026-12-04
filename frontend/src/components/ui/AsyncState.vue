<script setup lang="ts" generic="T">
import type { RemoteState } from '@/composables/useRemote'
import UiButton from './UiButton.vue'

/**
 * Renders the loading / error / empty states of a remote resource and hands the data to the
 * default slot on success. Every screen with remote data goes through this component.
 */
const props = withDefaults(
  defineProps<{
    state: RemoteState<T>
    isEmpty?: (data: T) => boolean
    loadingText?: string
    emptyTitle?: string
    emptyText?: string
  }>(),
  {
    isEmpty: () => false,
    loadingText: 'Cargando…',
    emptyTitle: 'No hay nada todavía',
    emptyText: undefined,
  },
)

defineEmits<{ retry: [] }>()
defineSlots<{ default(props: { data: T }): unknown; empty(): unknown }>()
</script>

<template>
  <div
    v-if="props.state.status === 'idle' || props.state.status === 'loading'"
    class="state"
    role="status"
    aria-live="polite"
  >
    <span class="spinner" aria-hidden="true" />
    <p class="muted">{{ loadingText }}</p>
  </div>

  <div v-else-if="props.state.status === 'error'" class="state" role="alert">
    <p class="title">No se pudo cargar</p>
    <p class="muted">{{ props.state.error.message }}</p>
    <p
      v-if="props.state.error.kind === 'network' || props.state.error.kind === 'timeout'"
      class="muted"
    >
      Comprueba que el backend está arrancado con <code>make dev</code>.
    </p>
    <UiButton @click="$emit('retry')">Reintentar</UiButton>
  </div>

  <template v-else-if="props.isEmpty(props.state.data)">
    <slot name="empty">
      <div class="state">
        <p class="title">{{ emptyTitle }}</p>
        <p v-if="emptyText" class="muted">{{ emptyText }}</p>
      </div>
    </slot>
  </template>

  <slot v-else :data="props.state.data" />
</template>

<style scoped>
.state {
  display: grid;
  justify-items: start;
  gap: var(--space-2);
  padding: var(--space-5) 0;
}

.state p {
  max-width: 60ch;
}

.title {
  font-weight: 600;
}

.spinner {
  width: 1rem;
  height: 1rem;
  border: 2px solid var(--color-line);
  border-top-color: var(--color-text-muted);
  border-radius: 50%;
  animation: spin 800ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
