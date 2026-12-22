<script setup lang="ts">
export type IconName =
  'editor' | 'history' | 'lora' | 'models' | 'settings' | 'pronosticos' | 'efectos' | 'lotes'

defineProps<{ name: IconName }>()
</script>

<!-- 20×20 line icons, stroke uses currentColor. -->
<template>
  <svg
    class="app-icon"
    viewBox="0 0 20 20"
    width="20"
    height="20"
    fill="none"
    stroke="currentColor"
    stroke-width="1.5"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="name === 'editor'">
      <rect x="3" y="3" width="14" height="14" rx="1.5" />
      <path d="m3 13 4-4 3 3 2-2 5 5" />
      <circle cx="13" cy="7" r="1.25" />
    </template>
    <template v-else-if="name === 'history'">
      <path d="M3.5 10a6.5 6.5 0 1 0 1.9-4.6" />
      <path d="M3 3.5v3h3" />
      <path d="M10 6.5V10l2.5 1.5" />
    </template>
    <template v-else-if="name === 'lora'">
      <circle cx="10" cy="10" r="6.5" />
      <circle cx="10" cy="10" r="2" />
    </template>
    <template v-else-if="name === 'models'">
      <path d="m10 2.5 6.5 3.75v7.5L10 17.5l-6.5-3.75v-7.5z" />
      <path d="M3.5 6.25 10 10l6.5-3.75M10 10v7.5" />
    </template>
    <template v-else-if="name === 'pronosticos'">
      <circle cx="10" cy="10" r="6.5" />
      <path d="M3.5 10h13M10 3.5v13" />
      <path d="M5.4 5.4c2.5 1.2 6.7 1.2 9.2 0M5.4 14.6c2.5-1.2 6.7-1.2 9.2 0" />
    </template>
    <template v-else-if="name === 'efectos'">
      <rect x="3" y="3" width="14" height="14" rx="1.5" />
      <path d="M3 14 14 3M3 9.5 9.5 3M8 17l9-9" />
    </template>
    <template v-else-if="name === 'lotes'">
      <rect x="6" y="6" width="11" height="11" rx="1.5" />
      <path d="M3 13.5V4.5A1.5 1.5 0 0 1 4.5 3h9" />
    </template>
    <template v-else>
      <path d="M4 5.5h7M15 5.5h1M4 14.5h1M9 14.5h7" />
      <circle cx="13" cy="5.5" r="2" />
      <circle cx="7" cy="14.5" r="2" />
    </template>
  </svg>
</template>
