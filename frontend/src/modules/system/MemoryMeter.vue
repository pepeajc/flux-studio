<script setup lang="ts">
import { computed } from 'vue'

import type { MemoryInfo } from '@/types/api'
import { formatBytes, formatPercent } from '@/utils/format'

const props = defineProps<{ memory: MemoryInfo }>()

const GIB = 1024 ** 3
// One cell per GB reads as "24 slots of memory" on the reference machine. Beyond this many
// cells the grid stops being legible, so larger machines fall back to a continuous bar.
const MAX_CELLS = 48

const totalGb = computed(() => Math.round(props.memory.total_bytes / GIB))
const usedRatio = computed(() =>
  props.memory.total_bytes > 0 ? 1 - props.memory.available_bytes / props.memory.total_bytes : 0,
)
const cells = computed(() => (totalGb.value > 0 && totalGb.value <= MAX_CELLS ? totalGb.value : 0))
const usedCells = computed(() => Math.round(usedRatio.value * cells.value))
const usedLabel = computed(() => formatPercent(props.memory.used_percent))
</script>

<template>
  <div class="meter">
    <p class="reading tabular">
      <span class="value">{{ formatBytes(memory.available_bytes) }}</span>
      <span class="muted">disponibles de {{ formatBytes(memory.total_bytes) }}</span>
    </p>

    <div
      class="bar"
      :class="{ continuous: cells === 0 }"
      role="meter"
      aria-label="Memoria unificada en uso"
      :aria-valuenow="Math.round(memory.used_percent)"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-valuetext="`${formatPercent(memory.used_percent)} en uso`"
      :style="cells === 0 ? { '--used': `${usedRatio * 100}%` } : { '--cells': cells }"
    >
      <span v-for="cell in cells" :key="cell" class="cell" :class="{ used: cell <= usedCells }" />
    </div>

    <p class="legend muted tabular">
      <span><span class="swatch used" aria-hidden="true" />En uso, {{ usedLabel }}</span>
      <span><span class="swatch" aria-hidden="true" />Disponible</span>
    </p>
  </div>
</template>

<style scoped>
.meter {
  display: grid;
  gap: var(--space-3);
}

.reading {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--space-3);
}

.value {
  font-size: var(--text-display);
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1;
}

.bar {
  display: grid;
  grid-template-columns: repeat(var(--cells), 1fr);
  gap: 3px;
  height: 2.25rem;
}

.cell {
  border: 1px solid var(--color-line);
  border-radius: 2px;
}

.cell.used {
  border-color: transparent;
  background: var(--color-text-muted);
}

.bar.continuous {
  display: block;
  border: 1px solid var(--color-line);
  border-radius: 2px;
  background: linear-gradient(
    to right,
    var(--color-text-muted) var(--used),
    transparent var(--used)
  );
}

.legend {
  display: flex;
  gap: var(--space-5);
  font-size: var(--text-sm);
}

.legend > span {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
}

.swatch {
  width: 0.75rem;
  height: 0.75rem;
  border: 1px solid var(--color-line);
  border-radius: 2px;
}

.swatch.used {
  border-color: transparent;
  background: var(--color-text-muted);
}
</style>
