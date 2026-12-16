<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { assetUrl } from '@/services/api'
import type { GenerationResponse } from '@/types/api'
import { formatDate, historyStatus } from './labels'

const props = defineProps<{ item: GenerationResponse; deleting: boolean }>()
const emit = defineEmits<{ remove: [] }>()

const status = computed(() => historyStatus(props.item))
/** The result when there is one; otherwise the original, dimmed. */
const thumbnail = computed(() => props.item.output_thumbnail ?? props.item.input_thumbnail)

/** Two-step confirmation lives here; the deletion itself is the parent's (the store's). */
const confirming = ref(false)

function confirmRemove() {
  confirming.value = false
  emit('remove')
}
</script>

<template>
  <div class="item">
    <RouterLink :to="`/history/${item.id}`" class="card">
      <div class="frame">
        <img
          :src="assetUrl(thumbnail.id)"
          :alt="item.output ? 'Resultado' : 'Original sin editar'"
          :class="{ dimmed: !item.output }"
          loading="lazy"
          draggable="false"
        />
      </div>
      <div class="caption">
        <p class="prompt">{{ item.prompt }}</p>
        <p class="meta muted">
          <span class="tabular">{{ formatDate(item.created_at) }}</span>
          <UiBadge :tone="status.tone" dot>{{ status.label }}</UiBadge>
          <UiBadge v-if="item.engine?.simulated">Simulado</UiBadge>
          <UiBadge v-if="item.lora">LoRA ×{{ item.lora.scale }}</UiBadge>
          <UiBadge v-if="item.effect">Efecto</UiBadge>
        </p>
      </div>
    </RouterLink>

    <div class="overlay" :class="{ confirming }">
      <template v-if="confirming">
        <span class="confirm-text">¿Borrar?</span>
        <UiButton variant="ghost" class="danger" :disabled="deleting" @click="confirmRemove">
          {{ deleting ? 'Borrando…' : 'Sí, borrar' }}
        </UiButton>
        <UiButton variant="ghost" @click="confirming = false">No</UiButton>
      </template>
      <UiButton v-else variant="ghost" class="trigger" @click="confirming = true">Borrar</UiButton>
    </div>
  </div>
</template>

<style scoped>
.item {
  position: relative;
  display: grid;
  gap: var(--space-2);
}

.card {
  display: grid;
  gap: var(--space-2);
  color: inherit;
  text-decoration: none;
}

/* Contact-sheet frame: fixed aspect, image letterboxed on the canvas tone. */
.frame {
  display: grid;
  place-items: center;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border-radius: var(--radius-control);
  background: var(--color-panel);
  outline: 1px solid transparent;
  transition: outline-color var(--duration-fast) ease;
}

.item:hover .frame,
.item:focus-within .frame {
  outline-color: var(--color-line);
}

.frame img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.dimmed {
  opacity: 0.45;
}

.caption {
  display: grid;
  gap: var(--space-1);
  min-width: 0;
}

.prompt {
  display: -webkit-box;
  overflow: hidden;
  font-size: var(--text-sm);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

/* Delete control, on top of the frame corner; revealed on hover or keyboard focus. */
.overlay {
  position: absolute;
  top: var(--space-2);
  right: var(--space-2);
  display: flex;
  align-items: center;
  gap: var(--space-1);
  opacity: 0;
  transition: opacity var(--duration-fast) ease;
}

.item:hover .overlay,
.item:focus-within .overlay,
.overlay.confirming {
  opacity: 1;
}

.trigger {
  height: 1.75rem;
  padding: 0 var(--space-2);
  font-size: var(--text-xs);
  background: color-mix(in srgb, var(--color-panel) 85%, transparent);
  border-color: var(--color-line);
}

.confirm-text {
  font-size: var(--text-xs);
  color: var(--color-text);
  background: color-mix(in srgb, var(--color-panel) 85%, transparent);
  padding: 0 var(--space-1);
}

.danger {
  color: var(--color-danger);
}
</style>
