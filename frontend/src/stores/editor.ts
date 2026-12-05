import { defineStore } from 'pinia'
import { computed, ref, shallowRef, watch } from 'vue'

import {
  resolveEngine,
  type EngineResolution,
  type ModelPreference,
} from '@/modules/editor/engineResolution'
import { loadImage, releaseImage, type LoadedImage } from '@/modules/editor/imageInput'
import {
  DEFAULT_PARAMETERS,
  effectiveSpecs,
  pinParameters,
  unsupportedParameters,
  type EditorParameterSpec,
  type GenerationParameters,
} from '@/modules/editor/parameters'
import {
  EngineError,
  getGenerationEngine,
  type GenerationEngine,
  type GenerationResult,
  type JobProgress,
} from '@/services/generation'
import { useModelsStore } from '@/stores/models'

export const MAX_PROMPT_LENGTH = 1000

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
  const engine = shallowRef<GenerationEngine>(getGenerationEngine())

  const image = shallowRef<LoadedImage | null>(null)
  const imageError = ref<string | null>(null)
  const prompt = ref('')
  const preference = ref<ModelPreference>('auto')
  const parameters = ref<GenerationParameters>({ ...DEFAULT_PARAMETERS })
  const job = shallowRef<JobState>({ status: 'idle' })
  let controller: AbortController | null = null

  const isRunning = computed(() => job.value.status === 'active')

  const resolution = computed<EngineResolution>(() =>
    resolveEngine(
      preference.value,
      models.models.status === 'success' ? models.models.data : [],
      models.simulatedEngineAvailable,
    ),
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
    if (!prompt.value.trim()) return 'Describe qué quieres cambiar.'
    if (prompt.value.length > MAX_PROMPT_LENGTH) {
      return `La instrucción no puede pasar de ${MAX_PROMPT_LENGTH} caracteres.`
    }
    const registry = models.models.status
    if (registry === 'error')
      return 'No se pudo consultar los motores. Comprueba la conexión con la API.'
    if (registry !== 'success') return 'Comprobando qué motores hay…'
    if (!resolution.value.model && !resolution.value.simulated) return resolution.value.reason
    return null
  })

  function clearResult() {
    job.value = { status: 'idle' }
  }

  /** Validates and loads a new input image. A new input invalidates the previous result. */
  async function setImage(file: File) {
    if (isRunning.value) return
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
    releaseImage(image.value)
    clearResult()
    image.value = null
    imageError.value = null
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
          prompt: prompt.value.trim(),
          modelPreference: preference.value,
          parameters: { ...parameters.value },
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
    prompt,
    preference,
    parameters,
    job,
    isRunning,
    resolution,
    parameterSpecs,
    ignoredParameters,
    blockReason,
    setImage,
    clearImage,
    run,
    cancel,
  }
})
