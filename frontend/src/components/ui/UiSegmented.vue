<script setup lang="ts" generic="T extends string">
/** Exclusive choice between a few options, as a radio group (arrow keys move the selection). */
defineProps<{
  options: readonly { value: T; label: string; disabled?: boolean }[]
  label: string
  name: string
}>()

const model = defineModel<T>({ required: true })
</script>

<template>
  <div class="ui-segmented" role="radiogroup" :aria-label="label">
    <label
      v-for="option in options"
      :key="option.value"
      class="option"
      :class="{ selected: model === option.value, disabled: option.disabled }"
    >
      <input
        v-model="model"
        type="radio"
        :name="name"
        :value="option.value"
        :disabled="option.disabled"
      />
      {{ option.label }}
    </label>
  </div>
</template>

<style scoped>
.ui-segmented {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
}

.option {
  position: relative;
  padding: var(--space-1) var(--space-3);
  border-radius: calc(var(--radius-control) - 1px);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  font-weight: 500;
  cursor: pointer;
  transition:
    color var(--duration-fast) ease,
    background-color var(--duration-fast) ease;
}

.option:hover:not(.disabled) {
  color: var(--color-text);
}

.option.selected {
  background: var(--color-raised);
  color: var(--color-text);
}

.option.disabled {
  cursor: default;
  opacity: 0.45;
}

/* Visually hidden but focusable: the label carries the visuals. */
input {
  position: absolute;
  inset: 0;
  margin: 0;
  opacity: 0;
  cursor: inherit;
}

.option:has(input:focus-visible) {
  outline: 2px solid var(--color-accent);
  outline-offset: 1px;
}
</style>
