<script setup lang="ts">
export type BadgeTone = 'neutral' | 'accent' | 'success' | 'warning' | 'danger'

withDefaults(defineProps<{ tone?: BadgeTone; dot?: boolean }>(), { tone: 'neutral', dot: false })
</script>

<template>
  <span class="ui-badge" :data-tone="tone">
    <span v-if="dot" class="dot" aria-hidden="true" />
    <slot />
  </span>
</template>

<style scoped>
.ui-badge {
  --tone: var(--color-text-muted);

  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: 0.0625rem var(--space-2);
  border: 1px solid color-mix(in srgb, var(--tone) 45%, transparent);
  border-radius: var(--radius-control);
  color: var(--tone);
  font-size: var(--text-xs);
  font-weight: 500;
  line-height: 1.4;
  white-space: nowrap;
}

.ui-badge[data-tone='accent'] {
  --tone: var(--color-accent);
}

.ui-badge[data-tone='success'] {
  --tone: var(--color-success);
}

.ui-badge[data-tone='warning'] {
  --tone: var(--color-warning);
}

.ui-badge[data-tone='danger'] {
  --tone: var(--color-danger);
}

.dot {
  width: 0.4375rem;
  height: 0.4375rem;
  border-radius: 50%;
  background: var(--tone);
}
</style>
