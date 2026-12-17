import { defineStore } from 'pinia'
import { computed, nextTick, ref, shallowRef, watch } from 'vue'

import {
  resolveEngine,
  resolveLoraEngine,
  type EngineResolution,
  type ModelPreference,
} from '@/modules/editor/engineResolution'
import { loadImage, releaseImage, type LoadedImage } from '@/modules/editor/imageInput'
import { cameraAngleLabel } from '@/modules/editor/labels'
import {
  DEFAULT_PARAMETERS,
  effectiveSpecs,
  engineDefaults,
  pinParameters,
  unsupportedParameters,
  type EditorParameterSpec,
  type GenerationParameters,
} from '@/modules/editor/parameters'
import { api, toApiError } from '@/services/api'
import {
  effectiveWorkingSide,
  suggestedWorkingSide,
  type WorkingSideMode,
} from '@/modules/editor/workingSize'
import {
  EngineError,
  getGenerationEngine,
  type GenerationEngine,
  type GenerationResult,
  type JobProgress,
} from '@/services/generation'
import { SAVED_PREFIX, useEffectsStore } from '@/stores/effects'
import { useLorasStore } from '@/stores/loras'
import { useModelsStore } from '@/stores/models'
import type { CameraAngle, GenerationEffect, GenerationResponse, LoraSummary } from '@/types/api'

export const MAX_PROMPT_LENGTH = 1000

/** Mirrors `MAX_LORA_SCALE` in backend/app/schemas/jobs.py. */
export const LORA_SCALE = { min: 0, max: 2, step: 0.05, default: 1 } as const

export type JobState =
  | { status: 'idle' }
  | { status: 'active'; progress: JobProgress }
  | { status: 'completed'; result: GenerationResult }
  | { status: 'failed'; error: EngineError }
  | { status: 'cancelled' }

/**
 * Editor session: input image, instruction, engine choice, parameters and the current job.
 * Lives in a store so a running edit survives navigating away (plan §8). One job at a time.
 */
export const useEditorStore = defineStore('editor', () => {
  const models = useModelsStore()
  const loras = useLorasStore()
  const effects = useEffectsStore()
  const engine = shallowRef<GenerationEngine>(getGenerationEngine())

  const image = shallowRef<LoadedImage | null>(null)
  const imageError = ref<string | null>(null)
  /** Something the user should know after opening an edit from the history (B-13). */
  const loadNotice = ref<string | null>(null)
  const prompt = ref('')
  const preference = ref<ModelPreference>('auto')
  const parameters = ref<GenerationParameters>({ ...DEFAULT_PARAMETERS })
  /** Longest side of the working copy sent to the engine (ADR 0014). */
  const workingSideMode = ref<WorkingSideMode>('auto')
  /** Adapter chosen in the LoRA section (null = none) and how strongly it applies. */
  const loraId = ref<string | null>(null)
  const loraScale = ref<number>(LORA_SCALE.default)
  /** Camera angle for the angle engine (ADR 0013). */
  const cameraAngle = ref<CameraAngle>('left45')
  /**
   * Colour effect applied to the result, whatever the engine. The spotlight has no position
   * here: the result does not exist yet, so the backend puts it on the result's main face.
   */
  const effectEnabled = ref(false)
  const effectPalette = ref('')
  const effectIntensity = ref(0.7)
  const effectFocus = ref(false)
  /** The main subject (the player) keeps its own colours. */
  const effectProtect = ref(false)
  const job = shallowRef<JobState>({ status: 'idle' })
  let controller: AbortController | null = null

  const isRunning = computed(() => job.value.status === 'active')

  /** The chosen adapter, if it still exists (a deleted run takes its adapter with it). */
  const selectedLora = computed<LoraSummary | null>(() => {
    if (!loraId.value || loras.loras.status !== 'success') return null
    return loras.loras.data.find((lora) => lora.id === loraId.value) ?? null
  })

  /** The angle engine takes a predefined angle instead of the instruction (ADR 0013). */
  const usesAngles = computed(() => preference.value === 'angles' && !selectedLora.value)

  const resolution = computed<EngineResolution>(() => {
    const available = models.models.status === 'success' ? models.models.data : []
    return selectedLora.value
      ? resolveLoraEngine(selectedLora.value, available, models.simulatedEngineAvailable)
      : resolveEngine(preference.value, available, models.simulatedEngineAvailable)
  })

  /** What Auto would use for this image and engine, shown next to the size selector. */
  const workingSideSuggestion = computed<number | null>(() =>
    image.value
      ? suggestedWorkingSide(image.value.width, image.value.height, resolution.value.model)
      : null,
  )

  /** Cap sent with the edit; the backend never upscales and enforces its own hard cap. */
  const workingSide = computed<number | null>(() =>
    image.value
      ? effectiveWorkingSide(
          workingSideMode.value,
          image.value.width,
          image.value.height,
          resolution.value.model,
        )
      : null,
  )

  // Choosing an adapter chooses its engine: start from that engine's defaults (the measured
  // setting), not from values meant for another engine that happen to fit its range.
  watch(
    () => selectedLora.value?.id,
    (id) => {
      if (id && !isRunning.value) {
        parameters.value = engineDefaults(parameters.value, resolution.value.model)
      }
    },
  )

  // Forget an adapter that disappeared from the list, so the editor never sends a stale id.
  watch(
    () => loras.loras,
    (state) => {
      if (state.status === 'success' && loraId.value && !selectedLora.value) loraId.value = null
    },
  )

  /** Parameters the resolved model will ignore. Values are kept, just flagged. */
  const ignoredParameters = computed(() => unsupportedParameters(resolution.value.model))

  /** What the resolved engine accepts (published by the backend, B-02). */
  const parameterSpecs = computed<readonly EditorParameterSpec[]>(() =>
    effectiveSpecs(resolution.value.model),
  )

  // Keep the parameters valid for the resolved engine: pinned values follow the engine's fixed
  // setting, adjustable ones are clamped (never while a job is running).
  watch(resolution, (next) => {
    if (isRunning.value) return
    parameters.value = pinParameters(parameters.value, next.model)
  })

  /** Why "Editar" is disabled, or null when an edit can start. */
  const blockReason = computed<string | null>(() => {
    if (isRunning.value) return 'Ya hay una edición en curso.'
    if (!image.value) return 'Carga una imagen para empezar.'
    if (!usesAngles.value && !prompt.value.trim()) return 'Describe qué quieres cambiar.'
    if (!usesAngles.value && prompt.value.length > MAX_PROMPT_LENGTH) {
      return `La instrucción no puede pasar de ${MAX_PROMPT_LENGTH} caracteres.`
    }
    const registry = models.models.status
    if (registry === 'error')
      return 'No se pudo consultar los motores. Comprueba la conexión con la API.'
    if (registry !== 'success') return 'Comprobando qué motores hay…'
    if (!resolution.value.model && !resolution.value.simulated) return resolution.value.reason
    return null
  })

  /** The effect to send, or null when it is off or no palette is chosen yet. */
  const effect = computed<GenerationEffect | null>(() => {
    if (!effectEnabled.value || !effectPalette.value) return null
    // A saved palette travels as its three colours (the effect needs no database lookup).
    const saved = effectPalette.value.startsWith(SAVED_PREFIX)
      ? effects.savedPalettes.find((item) => SAVED_PREFIX + item.id === effectPalette.value)
      : undefined
    if (effectPalette.value.startsWith(SAVED_PREFIX) && !saved) return null
    return {
      ...(saved ? { colors: { ...saved.colors } } : { palette: effectPalette.value }),
      intensity: effectIntensity.value,
      protect_subject: effectProtect.value ? 1 : 0,
      // No x/y: the backend finds the main face in the result itself.
      ...(effectFocus.value
        ? {
            foci: [
              {
                size: effects.defaultFocusSize,
                strength: effects.defaultFocusStrength,
                ratio: 1,
                // The editor's automatic spotlight is the classic white soft light.
                color: '#ffffff',
              },
            ],
          }
        : {}),
    }
  })

  /** Turning the effect on picks the first palette and its usual intensity. */
  async function setEffectEnabled(enabled: boolean) {
    effectEnabled.value = enabled
    if (!enabled) return
    await effects.load()
    if (!effectPalette.value && effects.palettes.length > 0) {
      selectEffectPalette(effects.palettes[0]!.id)
    }
  }

  /** Choosing a palette adopts its usual intensity, as in the Efectos screen. */
  function selectEffectPalette(id: string) {
    effectPalette.value = id
    const palette = id.startsWith(SAVED_PREFIX)
      ? effects.savedPalettes.find((item) => SAVED_PREFIX + item.id === id)
      : effects.palettes.find((item) => item.id === id)
    if (palette) effectIntensity.value = palette.intensity
  }

  /**
   * Preview of the effect on the input photo, so the palette can be judged by eye (the real
   * effect is applied to the engine's result, which is not known yet). The spotlight goes on the
   * face detected in the input photo, the closest stand-in for the main face of the result.
   */
  const effectPreviewUrl = ref<string | null>(null)
  const effectPreviewBusy = ref(false)
  const effectPreviewError = ref<string | null>(null)
  let previewRequest = 0
  let previewTimer: ReturnType<typeof setTimeout> | null = null
  const faceCache = new WeakMap<File, { x: number; y: number } | null>()

  function dropEffectPreview() {
    if (effectPreviewUrl.value !== null) URL.revokeObjectURL(effectPreviewUrl.value)
    effectPreviewUrl.value = null
  }

  async function mainFace(file: File): Promise<{ x: number; y: number } | null> {
    if (faceCache.has(file)) return faceCache.get(file) ?? null
    let face: { x: number; y: number } | null = null
    try {
      const found = await api.suggestEffectFocus(file)
      face = { x: found.x, y: found.y }
    } catch {
      // Without a position the preview simply goes without spotlight.
    }
    faceCache.set(file, face)
    return face
  }

  async function renderEffectPreview() {
    const source = image.value
    const wanted = effect.value
    const request = ++previewRequest
    if (!source || !wanted) {
      dropEffectPreview()
      effectPreviewBusy.value = false
      effectPreviewError.value = null
      return
    }
    effectPreviewBusy.value = true
    effectPreviewError.value = null
    try {
      const face = wanted.foci?.length ? await mainFace(source.file) : null
      if (request !== previewRequest) return
      const blob = await api.renderEffect({
        image: source.file,
        intensity: wanted.intensity,
        ...(wanted.protect_subject ? { protect_subject: wanted.protect_subject } : {}),
        ...(wanted.colors
          ? { colors: { ...wanted.colors } }
          : { palette: wanted.palette ?? undefined }),
        ...(face && wanted.foci
          ? { foci: wanted.foci.map((spot) => ({ ...spot, x: face.x, y: face.y })) }
          : {}),
      })
      if (request !== previewRequest) return
      dropEffectPreview()
      effectPreviewUrl.value = URL.createObjectURL(blob)
    } catch (error) {
      if (request === previewRequest) {
        dropEffectPreview()
        effectPreviewError.value = toApiError(error).message
      }
    } finally {
      if (request === previewRequest) effectPreviewBusy.value = false
    }
  }

  // The sliders fire continuously: wait a moment, and only the latest request may show.
  watch([effect, image], () => {
    if (previewTimer !== null) clearTimeout(previewTimer)
    previewTimer = setTimeout(() => void renderEffectPreview(), 200)
  })

  function clearResult() {
    job.value = { status: 'idle' }
  }

  /** Validates and loads a new input image. A new input invalidates the previous result. */
  async function setImage(file: File) {
    if (isRunning.value) return
    loadNotice.value = null
    const loaded = await loadImage(file)
    if (!loaded.ok) {
      imageError.value = loaded.error.message
      return
    }
    releaseImage(image.value)
    clearResult()
    image.value = loaded.image
    imageError.value = null
  }

  function clearImage() {
    if (isRunning.value) return
    loadNotice.value = null
    releaseImage(image.value)
    clearResult()
    image.value = null
    imageError.value = null
  }

  /**
   * Opens an edit from the history (B-13). `continue` takes the result as the new input, to keep
   * editing it; `repeat` takes the original and restores the instruction, engine, angle, adapter
   * and parameters, to try again. The seed always goes back to random, or "repeat" would only
   * reproduce the same image. Throws `ApiError` if the image cannot be downloaded.
   * Returns false when nothing was loaded (an edit is running, or the image was rejected).
   */
  async function loadFromGeneration(
    generation: GenerationResponse,
    mode: 'continue' | 'repeat',
  ): Promise<boolean> {
    if (isRunning.value) return false
    const asset = mode === 'continue' ? generation.output : generation.input
    if (!asset) return false

    const file = await api.fetchAssetFile(asset)
    await setImage(file)
    if (image.value?.file !== file) return false

    // Adapters load lazily; one may be needed to know whether this edit's still exists.
    if (generation.lora && loras.loras.status !== 'success') await loras.load()

    const angles = generation.angle ?? null
    let notice: string | null = null
    let nextParameters: GenerationParameters = { ...DEFAULT_PARAMETERS }
    loraId.value = null
    loraScale.value = LORA_SCALE.default
    // "Repeat" restores the effect; "continue" starts clean so it is not applied twice.
    effectEnabled.value = false
    effectFocus.value = false
    effectProtect.value = false
    if (mode === 'repeat' && generation.effect) {
      const used = generation.effect
      let palette = used.palette ?? ''
      if (used.colors) {
        // Own colours come back only if they are still a saved palette.
        await effects.load()
        const colors = used.colors
        const saved = effects.savedPalettes.find(
          (item) =>
            item.colors.shadows === colors.shadows &&
            item.colors.midtones === colors.midtones &&
            item.colors.highlights === colors.highlights,
        )
        palette = saved ? SAVED_PREFIX + saved.id : ''
        if (!saved) notice = 'El efecto usaba colores propios sin guardar: elige una paleta.'
      }
      if (palette) {
        effectEnabled.value = true
        effectPalette.value = palette
        effectIntensity.value = used.intensity ?? effectIntensity.value
        effectFocus.value = (used.foci?.length ?? 0) > 0
        effectProtect.value = (used.protect_subject ?? 0) > 0
      }
    }

    if (mode === 'continue') {
      // The angle engine has no instruction and its recipe is fixed: what follows is usually
      // a light change with Fast. Any other engine keeps its choice and parameters.
      prompt.value = ''
      preference.value = angles ? 'fast' : generation.model_preference
      if (!angles) nextParameters = { ...generation.parameters, seed: null }
    } else {
      cameraAngle.value = angles ?? cameraAngle.value
      prompt.value = angles ? '' : generation.prompt
      preference.value = generation.model_preference
      nextParameters = { ...generation.parameters, seed: null }
      if (generation.lora) {
        const adapter =
          loras.loras.status === 'success'
            ? loras.loras.data.find((lora) => lora.id === generation.lora?.adapter_id)
            : undefined
        if (adapter) {
          loraId.value = adapter.id
          loraScale.value = generation.lora.scale
        } else {
          notice = 'El LoRA de esta edición ya no existe: se ha cargado sin adaptador.'
        }
      }
    }

    // Let the watchers settle on the new engine first, then keep the restored values.
    await nextTick()
    parameters.value = pinParameters(nextParameters, resolution.value.model)
    loadNotice.value = notice
    return true
  }

  async function run() {
    if (blockReason.value || !image.value) return

    clearResult()
    // Send only what the resolved engine accepts, even if state was written directly.
    parameters.value = pinParameters(parameters.value, resolution.value.model)
    controller = new AbortController()
    job.value = { status: 'active', progress: { status: 'queued' } }

    try {
      const result = await engine.value.run(
        {
          image: image.value.file,
          // The angle engine ignores the instruction (the angle is its prompt); the history
          // still needs a readable one, so it records the chosen angle.
          prompt: usesAngles.value
            ? `Ángulo: ${cameraAngleLabel[cameraAngle.value]}`
            : prompt.value.trim(),
          // With a LoRA the adapter picks the engine; the preference must not veto it.
          modelPreference: selectedLora.value ? 'auto' : preference.value,
          parameters: { ...parameters.value },
          maxInputSide: workingSide.value ?? undefined,
          ...(effect.value ? { effect: effect.value } : {}),
          ...(usesAngles.value ? { angle: cameraAngle.value } : {}),
          ...(selectedLora.value
            ? { lora: { adapterId: selectedLora.value.id, scale: loraScale.value } }
            : {}),
        },
        (progress) => {
          if (job.value.status === 'active') job.value = { status: 'active', progress }
        },
        controller.signal,
      )
      job.value = { status: 'completed', result }
    } catch (error) {
      if (error instanceof EngineError && error.kind === 'cancelled') {
        job.value = { status: 'cancelled' }
      } else {
        const engineError =
          error instanceof EngineError
            ? error
            : new EngineError('inference', 'La edición falló por un error inesperado.')
        job.value = { status: 'failed', error: engineError }
      }
    } finally {
      controller = null
    }
  }

  function cancel() {
    controller?.abort()
  }

  return {
    engine,
    image,
    imageError,
    loadNotice,
    prompt,
    preference,
    parameters,
    workingSideMode,
    workingSideSuggestion,
    workingSide,
    loraId,
    loraScale,
    selectedLora,
    cameraAngle,
    effectEnabled,
    effectPalette,
    effectIntensity,
    effectFocus,
    effectProtect,
    effect,
    effectPreviewUrl,
    effectPreviewBusy,
    effectPreviewError,
    setEffectEnabled,
    selectEffectPalette,
    usesAngles,
    job,
    isRunning,
    resolution,
    parameterSpecs,
    ignoredParameters,
    blockReason,
    setImage,
    loadFromGeneration,
    clearImage,
    run,
    cancel,
  }
})
