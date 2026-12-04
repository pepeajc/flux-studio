<script setup lang="ts">
import { ref } from 'vue'

/**
 * Before/after comparator: the result is laid over the original and clipped at the split.
 * A native range input drives the split, so it works with mouse, touch and keyboard.
 */
const props = defineProps<{ before: string; after: string; width: number; height: number }>()

const split = ref(50)
</script>

<template>
  <div class="compare" :style="{ '--split': `${split}%`, '--ratio': props.width / props.height }">
    <img class="layer" :src="before" alt="Imagen original" draggable="false" />
    <img class="layer after" :src="after" alt="Imagen editada" draggable="false" />
    <span class="divider" aria-hidden="true" />
    <span class="tag left">Original</span>
    <span class="tag right">Resultado</span>
    <input
      v-model.number="split"
      class="handle"
      type="range"
      min="0"
      max="100"
      step="1"
      aria-label="Posición del comparador: a la izquierda el original, a la derecha el resultado"
    />
  </div>
</template>

<style scoped>
.compare {
  position: relative;
  display: grid;
  /* Exactly the image's box: the largest size with its ratio that fits the stage
     (the stage is a size container), so labels and divider sit on the image itself. */
  width: min(100cqw, 100cqh * var(--ratio));
  aspect-ratio: var(--ratio);
  overflow: hidden;
  user-select: none;
}

.layer {
  grid-area: 1 / 1;
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.after {
  clip-path: inset(0 0 0 var(--split));
}

.divider {
  position: absolute;
  top: 0;
  bottom: 0;
  left: var(--split);
  width: 2px;
  margin-left: -1px;
  background: var(--color-text);
  box-shadow: 0 0 0 1px rgb(0 0 0 / 35%);
  pointer-events: none;
}

.tag {
  position: absolute;
  top: var(--space-3);
  padding: 0.0625rem var(--space-2);
  border-radius: var(--radius-control);
  background: rgb(0 0 0 / 55%);
  color: #fff;
  font-size: var(--text-xs);
  pointer-events: none;
}

.tag.left {
  left: var(--space-3);
}

.tag.right {
  right: var(--space-3);
}

/* The whole surface is the slider; only the divider is visible. */
.handle {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: ew-resize;
}

.compare:has(.handle:focus-visible) .divider {
  background: var(--color-accent);
  width: 3px;
}
</style>
