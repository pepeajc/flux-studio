<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'default' | 'primary' | 'ghost'
    type?: 'button' | 'submit'
    disabled?: boolean
  }>(),
  { variant: 'default', type: 'button', disabled: false },
)
</script>

<template>
  <button :type="type" :disabled="disabled" class="ui-button" :data-variant="variant">
    <slot />
  </button>
</template>

<style scoped>
.ui-button {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  height: 2rem;
  padding: 0 var(--space-3);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-raised);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--duration-fast) ease;
}

.ui-button:hover:not(:disabled) {
  background: var(--color-line);
}

.ui-button[data-variant='primary'] {
  border-color: transparent;
  background: var(--color-accent);
  color: var(--color-accent-contrast);
}

.ui-button[data-variant='primary']:hover:not(:disabled) {
  background: color-mix(in srgb, var(--color-accent) 85%, white);
}

.ui-button[data-variant='ghost'] {
  border-color: transparent;
  background: transparent;
}

.ui-button:disabled {
  cursor: default;
  opacity: 0.5;
}
</style>
