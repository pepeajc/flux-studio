<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import UiBadge from '@/components/ui/UiBadge.vue'
import { assetUrl } from '@/services/api'
import type { GenerationResponse } from '@/types/api'
import { formatDate, historyStatus } from './labels'

const props = defineProps<{ item: GenerationResponse }>()

const status = computed(() => historyStatus(props.item))
/** The result when there is one; otherwise the original, dimmed. */
const thumbnail = computed(() => props.item.output_thumbnail ?? props.item.input_thumbnail)
</script>

<template>
  <RouterLink :to="`/history/${item.id}`" class="item">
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
      </p>
    </div>
  </RouterLink>
</template>

<style scoped>
.item {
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

.item:hover .frame {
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
</style>
