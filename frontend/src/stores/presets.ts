import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { useRemote } from '@/composables/useRemote'
import type { DraftDefaults } from '@/modules/batches/treatment'
import { api, toApiError } from '@/services/api'
import type { EffectPalette, Preset, PresetInput, SavedPalette } from '@/types/api'

/** Saved presets (B-40) and the palettes their forms offer. */
export const usePresetsStore = defineStore('presets', () => {
  const list = useRemote(() => api.getPresets())
  const palettesRemote = useRemote(() => api.getEffectPalettes())
  const savedRemote = useRemote(() => api.getSavedPalettes())

  const saving = ref(false)
  const saveError = ref<string | null>(null)
  const deletingId = ref<string | null>(null)
  const deleteError = ref<string | null>(null)

  const presets = computed<Preset[]>(() =>
    list.state.value.status === 'success' ? list.state.value.data : [],
  )
  const palettes = computed<EffectPalette[]>(() =>
    palettesRemote.state.value.status === 'success' ? palettesRemote.state.value.data.palettes : [],
  )
  const savedPalettes = computed<SavedPalette[]>(() =>
    savedRemote.state.value.status === 'success' ? savedRemote.state.value.data : [],
  )
  /** Values a new form starts from; null until the palettes are loaded. */
  const defaults = computed<DraftDefaults | null>(() => {
    const state = palettesRemote.state.value
    if (state.status !== 'success' || state.data.palettes.length === 0) return null
    const first = state.data.palettes[0]!
    return {
      palette: first.id,
      intensity: first.intensity,
      focusSize: state.data.default_focus_size,
      focusStrength: state.data.default_focus_strength,
    }
  })

  /** Presets plus the palettes; saved palettes are a nicety and may fail on their own. */
  async function load() {
    await Promise.all([list.load(), palettesRemote.load(), savedRemote.load()])
  }

  /** Creates (no id) or replaces a preset, then reloads the list. */
  async function save(body: PresetInput, id: string | null): Promise<Preset | null> {
    if (saving.value) return null
    saving.value = true
    saveError.value = null
    try {
      const saved = id ? await api.updatePreset(id, body) : await api.createPreset(body)
      await list.load()
      return saved
    } catch (error) {
      saveError.value = toApiError(error).message
      return null
    } finally {
      saving.value = false
    }
  }

  async function remove(id: string) {
    if (deletingId.value !== null) return
    deletingId.value = id
    deleteError.value = null
    try {
      await api.deletePreset(id)
      await list.load()
    } catch (error) {
      deleteError.value = toApiError(error).message
    } finally {
      deletingId.value = null
    }
  }

  return {
    state: list.state,
    presets,
    palettes,
    savedPalettes,
    defaults,
    load,
    saving,
    saveError,
    save,
    deletingId,
    deleteError,
    remove,
  }
})
