<script setup lang="ts">
import { RouterLink, useRoute } from 'vue-router'

import AppIcon, { type IconName } from './AppIcon.vue'

const items: { to: string; label: string; icon: IconName; also?: string[] }[] = [
  { to: '/editor', label: 'Editor', icon: 'editor' },
  { to: '/history', label: 'Historial', icon: 'history' },
  { to: '/pronosticos', label: 'Pronósticos', icon: 'pronosticos' },
  { to: '/efectos', label: 'Efectos', icon: 'efectos' },
  // Presets belong to the batches: they are what a batch is processed with (B-40).
  { to: '/lotes', label: 'Lotes', icon: 'lotes', also: ['/presets'] },
  { to: '/lora', label: 'LoRA', icon: 'lora' },
  { to: '/models', label: 'Modelos', icon: 'models' },
  { to: '/settings', label: 'Ajustes', icon: 'settings' },
]

const route = useRoute()
/** A section stays highlighted on its sub-pages too (e.g. /history/:id). */
const matches = (path: string) => route.path === path || route.path.startsWith(`${path}/`)
const isActive = (item: (typeof items)[number]) => [item.to, ...(item.also ?? [])].some(matches)
</script>

<template>
  <nav class="rail" aria-label="Principal">
    <span class="mark" aria-hidden="true">FS</span>
    <RouterLink
      v-for="item in items"
      :key="item.to"
      :to="item.to"
      class="item"
      :class="{ active: isActive(item) }"
      :aria-current="isActive(item) ? 'page' : undefined"
    >
      <AppIcon :name="item.icon" />
      <span>{{ item.label }}</span>
    </RouterLink>
  </nav>
</template>

<style scoped>
.rail {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: var(--space-1);
  padding: var(--space-2);
  border-right: 1px solid var(--color-line);
  background: var(--color-panel);
}

.mark {
  display: grid;
  place-items: center;
  height: calc(var(--topbar-height) - var(--space-2));
  margin-bottom: var(--space-2);
  font-weight: 700;
  letter-spacing: -0.02em;
}

.item {
  display: grid;
  justify-items: center;
  gap: 0.125rem;
  padding: var(--space-2) 0;
  border-radius: var(--radius-control);
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  text-decoration: none;
  transition:
    color var(--duration-fast) ease,
    background-color var(--duration-fast) ease;
}

.item:hover {
  color: var(--color-text);
}

.item.active {
  background: var(--color-raised);
  color: var(--color-text);
}

.item.active :deep(.app-icon) {
  color: var(--color-accent);
}
</style>
