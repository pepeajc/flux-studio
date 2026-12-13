<script setup lang="ts">
import { computed } from 'vue'

import UiBadge from '@/components/ui/UiBadge.vue'
import type { ModelInfo } from '@/types/api'
import { formatBytes } from '@/utils/format'
import { capabilityLabel, profileDescription, profileLabel, runtimeStatus } from './labels'

const props = defineProps<{ model: ModelInfo }>()

const status = computed(() => runtimeStatus[props.model.runtime.status])
const unverified = computed(() => props.model.verification === 'unverified')

/** `null` means "not verified yet", never "none" — say so instead of showing a dash. */
const facts = computed(() => [
  {
    term: 'Uso previsto',
    value: props.model.target_capabilities.map((c) => capabilityLabel[c]).join(', ') || null,
  },
  { term: 'Variante', value: props.model.variant },
  { term: 'Licencia', value: props.model.license },
  {
    term: 'Memoria estimada',
    value: props.model.cloud
      ? 'No aplica: se ejecuta en la nube'
      : props.model.estimated_memory_bytes === null
        ? null
        : formatBytes(props.model.estimated_memory_bytes),
  },
  { term: 'Origen de los pesos', value: props.model.source },
])
</script>

<template>
  <article class="model">
    <header class="head">
      <div class="identity">
        <h3>{{ model.name }}</h3>
        <p class="muted">
          {{ profileLabel[model.profile] }}. {{ profileDescription[model.profile] }}
        </p>
      </div>
      <div class="badges">
        <UiBadge v-if="model.cloud" tone="accent">Nube</UiBadge>
        <UiBadge v-if="unverified" tone="warning">Sin verificar</UiBadge>
        <UiBadge :tone="status.tone" dot>{{ status.label }}</UiBadge>
      </div>
    </header>

    <dl class="facts">
      <template v-for="fact in facts" :key="fact.term">
        <dt class="muted">{{ fact.term }}</dt>
        <dd :class="{ unknown: fact.value === null }">
          {{ fact.value ?? 'Pendiente de verificar' }}
        </dd>
      </template>
    </dl>

    <p class="notes">{{ model.notes }}</p>
    <p v-if="model.runtime.detail" class="muted detail">{{ model.runtime.detail }}</p>
  </article>
</template>

<style scoped>
.model {
  display: grid;
  gap: var(--space-4);
  padding: var(--space-5);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
}

.identity {
  display: grid;
  gap: var(--space-1);
}

.identity h3 {
  font-size: var(--text-lg);
}

.identity p {
  font-size: var(--text-sm);
}

.badges {
  display: flex;
  gap: var(--space-2);
}

.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: var(--space-2) var(--space-5);
  font-size: var(--text-sm);
}

.unknown {
  color: var(--color-text-muted);
  font-style: italic;
}

.notes {
  max-width: 70ch;
  font-size: var(--text-sm);
}

.detail {
  font-size: var(--text-sm);
}
</style>
