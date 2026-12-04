<script setup lang="ts">
import { useTemplateRef } from 'vue'

import UiButton from '@/components/ui/UiButton.vue'
import { ACCEPTED_EXTENSIONS } from './imageInput'

withDefaults(defineProps<{ variant?: 'default' | 'primary' | 'ghost'; disabled?: boolean }>(), {
  variant: 'default',
  disabled: false,
})
const emit = defineEmits<{ select: [file: File] }>()

const input = useTemplateRef<HTMLInputElement>('input')

function onChange(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) emit('select', file)
  target.value = '' // allow picking the same file again
}
</script>

<template>
  <UiButton :variant="variant" :disabled="disabled" @click="input?.click()">
    <slot>Elegir imagen</slot>
  </UiButton>
  <input
    ref="input"
    class="hidden-input"
    type="file"
    :accept="ACCEPTED_EXTENSIONS"
    tabindex="-1"
    aria-hidden="true"
    @change="onChange"
  />
</template>

<style scoped>
.hidden-input {
  display: none;
}
</style>
