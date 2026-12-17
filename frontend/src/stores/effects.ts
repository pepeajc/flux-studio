import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'

import { useRemote } from '@/composables/useRemote'
import { loadImage, releaseImage, type LoadedImage } from '@/modules/editor/imageInput'
import { api, toApiError } from '@/services/api'
import {
  MAX_BATCH,
  MAX_FOCI,
  type EffectFocusSuggestion,
  type EffectPalette,
  type SavedPalette,
} from '@/types/api'

/** The "pick the colours by hand" entry sits next to the ready-made palette ids. */
export const CUSTOM_PALETTE = 'custom'
/** Prefix of a saved palette's id where a palette id is expected (the editor's selector). */
export const SAVED_PREFIX = 'saved:'

const MAX_PALETTE_NAME = 40

const RENDER_DELAY_MS = 150
/** A spotlight starts white: the classic soft light. */
const WHITE = '#ffffff'

/**
 * Efectos: upload a photo, pick a palette (or three colours) and an intensity, and the backend
 * returns the gradient-map PNG. Nothing is persisted; the preview is an object URL made from
 * the response and the download reuses that same blob.
 *
 * The spotlight is optional. Its position starts at the main character's face (the backend
 * detects it when the photo is chosen) and can be moved by clicking on the preview.
 *
 * Changes re-render after a short pause (the slider and the colour pickers fire continuously),
 * and a request guard makes sure only the latest result wins.
 */
export const useEffectsStore = defineStore('effects', () => {
  const palettesRemote = useRemote(() => api.getEffectPalettes())
  const savedRemote = useRemote(() => api.getSavedPalettes())

  const image = ref<LoadedImage | null>(null)
  const loadError = ref<string | null>(null)
  const paletteId = ref<string>('')
  const intensity = ref(0.7)
  /** How much of its colours the main subject (the player) keeps: 0 = the effect covers all. */
  const protectSubject = ref(0)
  const customColors = ref({ shadows: '#000000', midtones: '#808080', highlights: '#ffffff' })

  // Spotlights: off by default, up to MAX_FOCI of them. One is selected at a time and the
  // controls (focusX, focusSize, …) act on it. Size and strength start from the backend defaults.
  interface Spotlight {
    x: number
    y: number
    size: number
    strength: number
    ratio: number
    /** Colour of the glow; white is the classic soft light. */
    color: string
    /** Detected face it sits on (index into the candidates), null if placed by hand. */
    face: number | null
  }
  const defaultFocusSize = ref(0.236)
  const defaultFocusStrength = ref(0.67)
  function newSpotlight(x = 0.5, y = 0.4): Spotlight {
    return {
      x,
      y,
      size: defaultFocusSize.value,
      strength: defaultFocusStrength.value,
      ratio: 1,
      color: WHITE,
      face: null,
    }
  }
  const focusEnabled = ref(false)
  const foci = ref<Spotlight[]>([newSpotlight()])
  const selectedFocus = ref(0)
  const current = computed(() => foci.value[selectedFocus.value]!)
  const focusX = computed({ get: () => current.value.x, set: (v) => (current.value.x = v) })
  const focusY = computed({ get: () => current.value.y, set: (v) => (current.value.y = v) })
  const focusSize = computed({
    get: () => current.value.size,
    set: (v) => (current.value.size = v),
  })
  const focusStrength = computed({
    get: () => current.value.strength,
    set: (v) => (current.value.strength = v),
  })
  const focusRatio = computed({
    get: () => current.value.ratio,
    set: (v) => (current.value.ratio = v),
  })
  const focusColor = computed({
    get: () => current.value.color,
    set: (v) => (current.value.color = v),
  })
  const activeFace = computed({
    get: () => current.value.face,
    set: (v) => (current.value.face = v),
  })
  const suggestion = ref<EffectFocusSuggestion | null>(null)

  // Saved palettes: picking one loads its colours into the custom picker, so it stays editable.
  const activeSavedId = ref<string | null>(null)
  const saveError = ref<string | null>(null)

  const previewUrl = ref<string | null>(null)
  const rendering = ref(false)
  const renderError = ref<string | null>(null)

  let latestRequest = 0
  let timer: ReturnType<typeof setTimeout> | null = null

  const palettes = computed<EffectPalette[]>(() =>
    palettesRemote.state.value.status === 'success' ? palettesRemote.state.value.data.palettes : [],
  )
  const savedPalettes = computed<SavedPalette[]>(() =>
    savedRemote.state.value.status === 'success' ? savedRemote.state.value.data : [],
  )
  /** Detected faces, the likely main character first. */
  const faces = computed(() => suggestion.value?.candidates ?? [])
  const isCustom = computed(() => paletteId.value === CUSTOM_PALETTE)
  const selectedPalette = computed(
    () => palettes.value.find((palette) => palette.id === paletteId.value) ?? null,
  )
  /** Changes whenever something that affects the spotlights does, so one watcher can follow it. */
  const focusKey = computed(() => (focusEnabled.value ? JSON.stringify(foci.value) : 'off'))
  const canRender = computed(
    () => image.value !== null && (isCustom.value || selectedPalette.value !== null),
  )

  function releasePreview() {
    if (previewUrl.value !== null) URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = null
  }

  async function load() {
    // Saved palettes are a nicety: if they fail to load, the built-in ones still work.
    await Promise.all([palettesRemote.load(), savedRemote.load()])
    const state = palettesRemote.state.value
    if (state.status !== 'success') return
    if (paletteId.value === '' && state.data.palettes.length > 0) {
      select(state.data.palettes[0]!.id)
      defaultFocusSize.value = state.data.default_focus_size
      defaultFocusStrength.value = state.data.default_focus_strength
      foci.value = [newSpotlight()]
      selectedFocus.value = 0
    }
  }

  /** Loads a saved palette's colours and intensity into the custom picker. */
  function selectSaved(id: string) {
    const saved = savedPalettes.value.find((item) => item.id === id)
    if (!saved) return
    customColors.value = { ...saved.colors }
    intensity.value = saved.intensity
    activeSavedId.value = saved.id
    paletteId.value = CUSTOM_PALETTE
  }

  /** Saves the three custom colours, with the current intensity, under a name. */
  async function saveCurrent(name: string): Promise<boolean> {
    const trimmed = name.trim()
    if (!trimmed) {
      saveError.value = 'Ponle un nombre a la paleta.'
      return false
    }
    if (trimmed.length > MAX_PALETTE_NAME) {
      saveError.value = `El nombre no puede pasar de ${MAX_PALETTE_NAME} caracteres.`
      return false
    }
    try {
      const created = await api.createSavedPalette({
        name: trimmed,
        colors: { ...customColors.value },
        intensity: intensity.value,
      })
      saveError.value = null
      await savedRemote.load()
      activeSavedId.value = created.id
      return true
    } catch (error) {
      saveError.value = toApiError(error).message
      return false
    }
  }

  async function deleteSaved(id: string) {
    try {
      await api.deleteSavedPalette(id)
      saveError.value = null
    } catch (error) {
      saveError.value = toApiError(error).message
      return
    }
    if (activeSavedId.value === id) activeSavedId.value = null
    await savedRemote.load()
  }

  /** Choosing a palette adopts its usual intensity; custom starts from the current look. */
  function select(id: string) {
    if (id.startsWith(SAVED_PREFIX)) return selectSaved(id.slice(SAVED_PREFIX.length))
    activeSavedId.value = null
    if (id === CUSTOM_PALETTE) {
      const stops = selectedPalette.value?.stops
      if (stops && stops.length >= 2) {
        customColors.value = {
          shadows: stops[0]!.color,
          midtones: stops[Math.floor(stops.length / 2)]!.color,
          highlights: stops[stops.length - 1]!.color,
        }
      }
    } else {
      const palette = palettes.value.find((item) => item.id === id)
      if (palette) intensity.value = palette.intensity
    }
    paletteId.value = id
  }

  async function setFile(file: File) {
    const result = await loadImage(file)
    if (!result.ok) {
      loadError.value = result.error.message
      return
    }
    loadError.value = null
    releaseImage(image.value)
    image.value = result.image
    suggestion.value = null
    foci.value = foci.value.map((spot) => ({ ...spot, face: null }))
    void detectFocus(result.image.file)
    await render()
  }

  /** Asks the backend where the main character's face is; a failure keeps the current point. */
  async function detectFocus(file: File) {
    try {
      const found = await api.suggestEffectFocus(file)
      if (image.value?.file !== file) return // another photo was chosen meanwhile
      suggestion.value = found
      // The detected face is the first spotlight's default place.
      const first = foci.value[0]!
      first.x = found.x
      first.y = found.y
      first.face = found.candidates && found.candidates.length > 0 ? 0 : null
    } catch {
      // Not essential: the spotlight can still be placed by hand.
    }
  }

  /** Back to the detected point (the main character's face). */
  function resetFocus() {
    if (suggestion.value === null) return
    focusX.value = suggestion.value.x
    focusY.value = suggestion.value.y
    activeFace.value = faces.value.length > 0 ? 0 : null
  }

  /** Puts the spotlight on the next detected face (the person may want another player). */
  function nextFace() {
    if (faces.value.length < 2) return
    const index = ((activeFace.value ?? -1) + 1) % faces.value.length
    const face = faces.value[index]!
    focusX.value = face.x
    focusY.value = face.y
    activeFace.value = index
  }

  /**
   * Moves the spotlight. A point close to a detected face snaps to its centre (within 70 % of
   * the face's height, measured in pixels so a wide photo does not stretch the distance).
   */
  function moveFocus(x: number, y: number) {
    const px = Math.min(1, Math.max(0, x))
    const py = Math.min(1, Math.max(0, y))
    const width = image.value?.width ?? 1
    const height = image.value?.height ?? 1
    let nearest: { index: number; distance: number } | null = null
    faces.value.forEach((face, index) => {
      const distance = Math.hypot((face.x - px) * width, (face.y - py) * height)
      if (
        distance <= face.size * height * 0.7 &&
        (nearest === null || distance < nearest.distance)
      ) {
        nearest = { index, distance }
      }
    })
    const hit = nearest as { index: number; distance: number } | null
    if (hit) {
      const face = faces.value[hit.index]!
      focusX.value = face.x
      focusY.value = face.y
      activeFace.value = hit.index
    } else {
      focusX.value = px
      focusY.value = py
      activeFace.value = null
    }
  }

  /** Adds a spotlight (up to MAX_FOCI) and selects it; place it with a click on the photo. */
  function addFocus() {
    if (foci.value.length >= MAX_FOCI) return
    foci.value.push(newSpotlight())
    selectedFocus.value = foci.value.length - 1
  }

  function removeFocus(index: number) {
    if (foci.value.length < 2 || index < 0 || index >= foci.value.length) return
    foci.value.splice(index, 1)
    selectedFocus.value = Math.min(selectedFocus.value, foci.value.length - 1)
  }

  function selectFocus(index: number) {
    if (index >= 0 && index < foci.value.length) selectedFocus.value = index
  }

  async function render() {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
    const source = image.value
    if (!canRender.value || source === null) {
      releasePreview()
      return
    }

    const request = ++latestRequest
    rendering.value = true
    renderError.value = null
    try {
      const blob = await api.renderEffect({
        image: source.file,
        intensity: intensity.value,
        ...(isCustom.value ? { colors: { ...customColors.value } } : { palette: paletteId.value }),
        ...(protectSubject.value > 0 ? { protect_subject: protectSubject.value } : {}),
        ...(focusEnabled.value
          ? {
              foci: foci.value.map(({ x, y, size, strength, ratio, color }) => ({
                x,
                y,
                size,
                strength,
                ratio,
                color,
              })),
            }
          : {}),
      })
      if (request !== latestRequest) return
      releasePreview()
      previewUrl.value = URL.createObjectURL(blob)
    } catch (error) {
      if (request === latestRequest) {
        releasePreview()
        renderError.value = toApiError(error).message
      }
    } finally {
      if (request === latestRequest) rendering.value = false
    }
  }

  function scheduleRender() {
    if (timer !== null) clearTimeout(timer)
    timer = setTimeout(() => void render(), RENDER_DELAY_MS)
  }

  watch([paletteId, intensity, customColors, focusKey, protectSubject], scheduleRender, {
    deep: true,
  })

  // Touching a colour makes it a new look: it is no longer the saved palette that was loaded.
  watch(
    customColors,
    () => {
      const saved = savedPalettes.value.find((item) => item.id === activeSavedId.value)
      if (
        saved &&
        Object.entries(saved.colors).some(
          ([k, v]) => customColors.value[k as keyof typeof customColors.value] !== v,
        )
      ) {
        activeSavedId.value = null
      }
    },
    { deep: true },
  )

  // Batch: the current look on several photos at once, downloaded as one ZIP.
  const batchFiles = ref<File[]>([])
  const batchBusy = ref(false)
  const batchError = ref<string | null>(null)

  function addBatchFiles(files: File[]) {
    const merged = [...batchFiles.value, ...files]
    batchFiles.value = merged.slice(0, MAX_BATCH)
    batchError.value =
      merged.length > MAX_BATCH ? `Se admiten como mucho ${MAX_BATCH} fotos a la vez.` : null
  }

  function removeBatchFile(index: number) {
    batchFiles.value = batchFiles.value.filter((_, i) => i !== index)
    batchError.value = null
  }

  function clearBatch() {
    batchFiles.value = []
    batchError.value = null
  }

  /** Renders the batch and returns the ZIP, or null on failure (the error is in `batchError`). */
  async function renderBatch(): Promise<Blob | null> {
    if (batchFiles.value.length === 0 || batchBusy.value) return null
    if (!isCustom.value && selectedPalette.value === null) return null
    batchBusy.value = true
    batchError.value = null
    try {
      // The spotlight keeps the look of the selected one but lands on each photo's own face.
      const spot = focusEnabled.value ? current.value : null
      return await api.renderEffectBatch({
        images: batchFiles.value,
        intensity: intensity.value,
        ...(isCustom.value ? { colors: { ...customColors.value } } : { palette: paletteId.value }),
        ...(protectSubject.value > 0 ? { protect_subject: protectSubject.value } : {}),
        ...(spot
          ? {
              spotlight: {
                size: spot.size,
                strength: spot.strength,
                ratio: spot.ratio,
                color: spot.color,
              },
            }
          : {}),
      })
    } catch (error) {
      batchError.value = toApiError(error).message
      return null
    } finally {
      batchBusy.value = false
    }
  }

  /** Frees the object URLs when leaving the screen. */
  function release() {
    if (timer !== null) clearTimeout(timer)
    timer = null
    releasePreview()
    releaseImage(image.value)
    image.value = null
  }

  return {
    palettesState: palettesRemote.state,
    load,
    palettes,
    savedPalettes,
    activeSavedId,
    saveError,
    saveCurrent,
    deleteSaved,
    paletteId,
    isCustom,
    intensity,
    customColors,
    focusEnabled,
    foci,
    selectedFocus,
    defaultFocusSize,
    defaultFocusStrength,
    focusX,
    focusY,
    focusSize,
    focusStrength,
    focusRatio,
    focusColor,
    protectSubject,
    suggestion,
    faces,
    activeFace,
    image,
    loadError,
    previewUrl,
    rendering,
    renderError,
    canRender,
    select,
    setFile,
    resetFocus,
    moveFocus,
    nextFace,
    addFocus,
    removeFocus,
    selectFocus,
    render,
    batchFiles,
    batchBusy,
    batchError,
    addBatchFiles,
    removeBatchFile,
    clearBatch,
    renderBatch,
    release,
  }
})
