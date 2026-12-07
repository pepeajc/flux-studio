<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'

import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import type { DatasetResponse } from '@/types/api'
import { modeLabel } from './labels'
import { formatDateTime } from '@/utils/format'

defineProps<{ item: DatasetResponse; deleting: boolean }>()
const emit = defineEmits<{ remove: [] }>()

/** Two-step confirmation lives here; the deletion itself is the parent's (the store's). */
const confirming = ref(false)

function confirmRemove() {
  confirming.value = false
  emit('remove')
}
</script>

<template>
  <div class="item">
    <RouterLink :to="`/lora/datasets/${item.id}`" class="card">
      <div class="head">
        <p class="name">{{ item.name }}</p>
        <UiBadge>{{ modeLabel[item.mode] }}</UiBadge>
      </div>
      <p class="meta muted">
        {{ item.item_count }} {{ item.item_count === 1 ? 'imagen' : 'imágenes' }}
        <span aria-hidden="true">·</span>
        <span class="tabular">{{ formatDateTime(item.updated_at) }}</span>
      </p>
      <p v-if="item.notes" class="notes muted">{{ item.notes }}</p>
    </RouterLink>

    <div class="overlay" :class="{ confirming }">
      <template v-if="confirming">
        <span class="confirm-text">¿Borrar con sus imágenes?</span>
        <UiButton variant="ghost" class="danger" :disabled="deleting" @click="confirmRemove">
          {{ deleting ? 'Borrando…' : 'Sí, borrar' }}
        </UiButton>
        <UiButton variant="ghost" @click="confirming = false">No</UiButton>
      </template>
      <UiButton v-else variant="ghost" @click="confirming = true">Borrar</UiButton>
    </div>
  </div>
</template>

<style scoped>
.item {
  position: relative;
  display: grid;
  gap: var(--space-2);
  padding: var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
  outline: 1px solid transparent;
  transition: outline-color var(--duration-fast) ease;
}

.item:hover,
.item:focus-within {
  outline-color: var(--color-line);
}

.card {
  display: grid;
  gap: var(--space-1);
  color: inherit;
  text-decoration: none;
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.name {
  font-size: var(--text-md);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.notes {
  display: -webkit-box;
  overflow: hidden;
  font-size: var(--text-xs);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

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

.confirm-text {
  padding: 0 var(--space-1);
  font-size: var(--text-xs);
}

.danger {
  color: var(--color-danger);
}
</style>
