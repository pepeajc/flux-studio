import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

import { MAX_PROMPT_LENGTH, useEditorStore } from '../editor'
import { useEffectsStore } from '../effects'
import { useLorasStore } from '../loras'
import { useModelsStore } from '../models'
import {
  effectPalettesFixture,
  flux3Fixture,
  savedPaletteFixture,
  generationFixture,
  imageFile,
  kleinBaseFixture,
  kleinFixture,
  loraFixture,
  modelFixture,
  qwenAnglesFixture,
  scriptedEngine,
} from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import { EngineError } from '@/services/generation'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

/** Registry as the dev backend reports it: models not installed, simulated engine on. */
async function loadRegistry(simulated = true) {
  vi.spyOn(api, 'getModels').mockResolvedValue({
    simulated_engine_available: simulated,
    models: [modelFixture()],
  })
  await useModelsStore().load()
}

async function readyEditor() {
  await loadRegistry()
  const editor = useEditorStore()
  const engine = scriptedEngine()
  editor.engine = engine
  await editor.setImage(imageFile())
  editor.prompt = 'cambia el cielo'
  return { editor, engine }
}

describe('editor store', () => {
  it('explains what is missing before an edit can start', async () => {
    const editor = useEditorStore()
    editor.engine = scriptedEngine()
    expect(editor.blockReason).toBe('Carga una imagen para empezar.')

    await editor.setImage(imageFile())
    expect(editor.blockReason).toBe('Describe qué quieres cambiar.')

    editor.prompt = '   '
    expect(editor.blockReason).toBe('Describe qué quieres cambiar.')

    editor.prompt = 'x'.repeat(MAX_PROMPT_LENGTH + 1)
    expect(editor.blockReason).toContain(`${MAX_PROMPT_LENGTH} caracteres`)

    editor.prompt = 'cambia el cielo'
    expect(editor.blockReason).toBe('Comprobando qué motores hay…')

    await loadRegistry()
    expect(editor.blockReason).toBeNull()
  })

  it('refuses to edit when the backend has no engine at all', async () => {
    const { editor } = await readyEditor()
    await loadRegistry(false)

    expect(editor.resolution.simulated).toBe(false)
    expect(editor.blockReason).toBe('Ningún motor está instalado todavía.')
  })

  it('explains when the registry cannot be reached', async () => {
    vi.spyOn(api, 'getModels').mockRejectedValue(new Error('down'))
    await useModelsStore().load()
    const editor = useEditorStore()
    await editor.setImage(imageFile())
    editor.prompt = 'cambia el cielo'

    expect(editor.blockReason).toContain('No se pudo consultar los motores')
  })

  it('rejects an invalid image and keeps the previous one', async () => {
    const { editor } = await readyEditor()
    const previous = editor.image

    await editor.setImage(new File(['x'], 'anim.gif', { type: 'image/gif' }))

    expect(editor.imageError).toContain('Formato no admitido')
    expect(editor.image).toBe(previous)
  })

  it('runs an edit, tracks progress and stores the result', async () => {
    const { editor, engine } = await readyEditor()

    const running = editor.run()
    expect(editor.isRunning).toBe(true)

    engine.emit({ status: 'running', step: 3, totalSteps: 10 })
    expect(editor.job).toEqual({
      status: 'active',
      progress: { status: 'running', step: 3, totalSteps: 10 },
    })

    engine.succeed()
    await running

    expect(editor.job.status).toBe('completed')
    expect(engine.lastRequest?.prompt).toBe('cambia el cielo')
    expect(engine.lastRequest?.modelPreference).toBe('auto')
  })

  it('sends the working-copy size, auto by default and explicit on request', async () => {
    const { editor, engine } = await readyEditor()

    // The fixture model has no engine spec, so Auto keeps the 800×600 input as is.
    expect(editor.workingSide).toBe(800)

    editor.workingSideMode = 512
    const running = editor.run()
    expect(engine.lastRequest?.maxInputSide).toBe(512)

    engine.succeed()
    await running
  })

  it('sends a trimmed prompt and a copy of the parameters', async () => {
    const { editor, engine } = await readyEditor()
    editor.prompt = '  cambia el cielo  '

    const running = editor.run()
    editor.parameters.steps = 99 // edits during the run must not leak into the request
    engine.succeed()
    await running

    expect(engine.lastRequest?.prompt).toBe('cambia el cielo')
    expect(engine.lastRequest?.parameters.steps).toBe(28)
  })

  it('records engine failures with their kind', async () => {
    const { editor, engine } = await readyEditor()

    const running = editor.run()
    engine.fail(new EngineError('out_of_memory', 'Sin memoria'))
    await running

    expect(editor.job).toMatchObject({ status: 'failed', error: { kind: 'out_of_memory' } })
  })

  it('wraps unexpected errors as inference failures', async () => {
    const { editor, engine } = await readyEditor()

    const running = editor.run()
    engine.fail(new TypeError('boom'))
    await running

    expect(editor.job).toMatchObject({ status: 'failed', error: { kind: 'inference' } })
  })

  it('cancels a running edit', async () => {
    const { editor } = await readyEditor()

    const running = editor.run()
    editor.cancel()
    await running

    expect(editor.job.status).toBe('cancelled')
  })

  it('does not start a second edit while one is running', async () => {
    const { editor, engine } = await readyEditor()

    const first = editor.run()
    await editor.run()
    expect(engine.runs).toBe(1)

    engine.succeed()
    await first
  })

  it('a new image discards the previous result', async () => {
    const { editor, engine } = await readyEditor()
    const running = editor.run()
    engine.succeed()
    await running
    expect(editor.job.status).toBe('completed')

    await editor.setImage(imageFile('otra.png'))

    expect(editor.job.status).toBe('idle')
  })

  it('previews the engine Auto would use from the registry', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [
        modelFixture({ profile: 'quality' }),
        modelFixture({
          id: 'klein',
          name: 'Klein',
          profile: 'fast',
          runtime: { status: 'available', detail: null },
        }),
      ],
    })
    await useModelsStore().load()
    const editor = useEditorStore()

    expect(editor.resolution.model?.name).toBe('Klein')
    editor.preference = 'quality'
    expect(editor.resolution.model).toBeNull()
  })

  it('pins the parameters to what the resolved engine fixes', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [kleinFixture()],
    })
    const editor = useEditorStore()
    editor.parameters.steps = 28
    editor.parameters.guidance = 3.5

    await useModelsStore().load()

    expect(editor.parameters.steps).toBe(4)
    expect(editor.parameters.guidance).toBe(1)
    expect(editor.ignoredParameters).toEqual([]) // klein's spec includes both keys
  })

  it('sends the pinned values even if state was written directly', async () => {
    const { editor, engine } = await readyEditor()
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [kleinFixture()],
    })
    await useModelsStore().load()
    editor.parameters.steps = 28

    const running = editor.run()
    engine.succeed()
    await running

    expect(engine.lastRequest?.parameters.steps).toBe(4)
    expect(engine.lastRequest?.parameters.guidance).toBe(1)
  })
})

describe('editor store with a LoRA', () => {
  async function loraEditor(loras = [loraFixture()]) {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [flux3Fixture(), kleinFixture(), kleinBaseFixture()],
    })
    vi.spyOn(api, 'getLoras').mockResolvedValue(loras)
    await useModelsStore().load()
    await useLorasStore().load()
    const editor = useEditorStore()
    const engine = scriptedEngine()
    editor.engine = engine
    await editor.setImage(imageFile())
    editor.prompt = 'estilo acuarela'
    return { editor, engine }
  }

  it('lets the adapter fix the engine and its parameters', async () => {
    const { editor } = await loraEditor()
    editor.preference = 'quality'
    expect(editor.resolution.model?.id).toBe('flux3-image-klein')

    editor.loraId = 'lora-1'
    await nextTick()

    expect(editor.selectedLora?.dataset_name).toBe('Acuarelas')
    expect(editor.resolution.model?.id).toBe('flux2-klein-base-4b')
    // The engine's measured defaults, not the provisional 28 steps / 3.5 that fit its range.
    expect(editor.parameters.steps).toBe(50)
    expect(editor.parameters.guidance).toBe(1)
  })

  it('keeps values the user adjusts after choosing the adapter', async () => {
    const { editor } = await loraEditor()
    editor.loraId = 'lora-1'
    await nextTick()

    editor.parameters.steps = 20
    editor.parameters.guidance = 1.5
    await nextTick()

    expect(editor.parameters).toMatchObject({ steps: 20, guidance: 1.5 })
  })

  it('sends the adapter and scale, and never lets the preference veto it', async () => {
    const { editor, engine } = await loraEditor()
    editor.preference = 'quality'
    editor.loraId = 'lora-1'
    editor.loraScale = 0.6
    await nextTick()

    void editor.run()

    expect(engine.lastRequest?.modelPreference).toBe('auto')
    expect(engine.lastRequest?.lora).toEqual({ adapterId: 'lora-1', scale: 0.6 })
  })

  it('sends no LoRA when none is chosen', async () => {
    const { editor, engine } = await loraEditor()

    void editor.run()

    expect(engine.lastRequest?.lora).toBeUndefined()
  })

  it('forgets an adapter that no longer exists', async () => {
    const { editor } = await loraEditor()
    editor.loraId = 'lora-1'
    await nextTick()

    vi.spyOn(api, 'getLoras').mockResolvedValue([])
    await useLorasStore().load()
    await nextTick()

    expect(editor.loraId).toBeNull()
    expect(editor.selectedLora).toBeNull()
  })
})

describe('editor store with the angle engine', () => {
  async function anglesEditor() {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [flux3Fixture(), kleinFixture(), qwenAnglesFixture()],
    })
    vi.spyOn(api, 'getLoras').mockResolvedValue([loraFixture()])
    await useModelsStore().load()
    await useLorasStore().load()
    const editor = useEditorStore()
    const engine = scriptedEngine()
    editor.engine = engine
    await editor.setImage(imageFile())
    editor.preference = 'angles'
    await nextTick()
    return { editor, engine }
  }

  it('is never what Auto picks', async () => {
    const { editor } = await anglesEditor()
    editor.preference = 'auto'
    expect(editor.resolution.model?.id).toBe('flux3-image-klein')
  })

  it('needs no instruction and pins the measured recipe', async () => {
    const { editor } = await anglesEditor()

    expect(editor.usesAngles).toBe(true)
    expect(editor.resolution.model?.id).toBe('qwen-image-edit-2511-angles')
    expect(editor.blockReason).toBeNull()
    expect(editor.parameters).toMatchObject({ steps: 8, guidance: 1 })
  })

  it('sends the angle and records it as the instruction, not the typed text', async () => {
    const { editor, engine } = await anglesEditor()
    editor.prompt = 'algo escrito antes'
    editor.cameraAngle = 'high30'

    void editor.run()

    expect(engine.lastRequest?.modelPreference).toBe('angles')
    expect(engine.lastRequest?.angle).toBe('high30')
    expect(engine.lastRequest?.prompt).toBe('Ángulo: Desde arriba (30°)')
    expect(engine.lastRequest?.lora).toBeUndefined()
  })

  it('sends no angle with the other engines', async () => {
    const { editor, engine } = await anglesEditor()
    editor.preference = 'fast'
    editor.prompt = 'cambia el cielo'

    void editor.run()

    expect(engine.lastRequest?.angle).toBeUndefined()
    expect(engine.lastRequest?.prompt).toBe('cambia el cielo')
  })
})

describe('editor store reopening a history edit (B-13)', () => {
  const output = {
    id: 'out-1',
    mime_type: 'image/png',
    width: 1200,
    height: 800,
    size_bytes: 1000,
    filename: 'resultado.png',
  }

  async function historyEditor(loras = [loraFixture()]) {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [flux3Fixture(), kleinFixture(), kleinBaseFixture(), qwenAnglesFixture()],
    })
    vi.spyOn(api, 'getLoras').mockResolvedValue(loras)
    const fetchAsset = vi
      .spyOn(api, 'fetchAssetFile')
      .mockImplementation(async (asset) => imageFile(asset.filename))
    await useModelsStore().load()
    await useLorasStore().load()
    const editor = useEditorStore()
    editor.engine = scriptedEngine()
    return { editor, fetchAsset }
  }

  it('continue: takes the result as the new input and clears the instruction', async () => {
    const { editor, fetchAsset } = await historyEditor()
    editor.prompt = 'algo viejo'
    const generation = generationFixture({
      output,
      model_preference: 'quality',
      parameters: { seed: 7, steps: 16, guidance: 1 },
    })

    expect(await editor.loadFromGeneration(generation, 'continue')).toBe(true)

    expect(fetchAsset).toHaveBeenCalledWith(output)
    expect(editor.image?.file.name).toBe('resultado.png')
    expect(editor.prompt).toBe('')
    expect(editor.preference).toBe('quality')
    expect(editor.parameters.seed).toBeNull()
  })

  it('continue after an angle edit goes to Fast, which is what changes the light', async () => {
    const { editor } = await historyEditor()
    const generation = generationFixture({
      output,
      model_preference: 'angles',
      angle: 'left45',
      prompt: 'Ángulo: 45° a la izquierda',
    })

    await editor.loadFromGeneration(generation, 'continue')

    expect(editor.preference).toBe('fast')
    expect(editor.prompt).toBe('')
    expect(editor.usesAngles).toBe(false)
  })

  it('repeat: takes the original and restores the instruction, engine and parameters', async () => {
    const { editor, fetchAsset } = await historyEditor()
    const generation = generationFixture({
      output,
      prompt: 'cielo de atardecer',
      model_preference: 'quality',
      parameters: { seed: 7, steps: 16, guidance: 1 },
    })

    await editor.loadFromGeneration(generation, 'repeat')

    expect(fetchAsset).toHaveBeenCalledWith(generation.input)
    expect(editor.prompt).toBe('cielo de atardecer')
    expect(editor.preference).toBe('quality')
    expect(editor.parameters.seed).toBeNull() // random: repeating would give the same image
    expect(editor.loadNotice).toBeNull()
  })

  it('repeat restores the camera angle of an angle edit', async () => {
    const { editor } = await historyEditor()
    const generation = generationFixture({
      output,
      model_preference: 'angles',
      angle: 'high30',
      prompt: 'Ángulo: Desde arriba (30°)',
    })

    await editor.loadFromGeneration(generation, 'repeat')

    expect(editor.preference).toBe('angles')
    expect(editor.cameraAngle).toBe('high30')
    expect(editor.usesAngles).toBe(true)
  })

  it('repeat restores the adapter and its intensity', async () => {
    const { editor } = await historyEditor()
    const generation = generationFixture({
      output,
      model_preference: 'auto',
      lora: { adapter_id: 'lora-1', scale: 0.7 },
    })

    await editor.loadFromGeneration(generation, 'repeat')

    expect(editor.loraId).toBe('lora-1')
    expect(editor.loraScale).toBe(0.7)
    expect(editor.loadNotice).toBeNull()
  })

  it('repeat says so when the adapter no longer exists', async () => {
    const { editor } = await historyEditor([])
    const generation = generationFixture({
      output,
      lora: { adapter_id: 'borrado', scale: 1 },
    })

    await editor.loadFromGeneration(generation, 'repeat')

    expect(editor.loraId).toBeNull()
    expect(editor.loadNotice).toContain('ya no existe')
    expect(editor.image).not.toBeNull()
  })

  it('does nothing without a result to continue from, or while an edit runs', async () => {
    const { editor, fetchAsset } = await historyEditor()

    expect(await editor.loadFromGeneration(generationFixture(), 'continue')).toBe(false)
    expect(fetchAsset).not.toHaveBeenCalled()

    editor.job = { status: 'active', progress: { status: 'running' } }
    expect(await editor.loadFromGeneration(generationFixture({ output }), 'repeat')).toBe(false)
    expect(fetchAsset).not.toHaveBeenCalled()
  })

  it('lets a failed download reach the caller and keeps the current image', async () => {
    const { editor } = await historyEditor()
    await editor.setImage(imageFile('actual.png'))
    vi.spyOn(api, 'fetchAssetFile').mockRejectedValue(new ApiError('network', 'sin conexión'))

    await expect(
      editor.loadFromGeneration(generationFixture({ output }), 'continue'),
    ).rejects.toThrow('sin conexión')
    expect(editor.image?.file.name).toBe('actual.png')
  })
})

describe('editor store with a colour effect', () => {
  async function effectEditor() {
    vi.spyOn(api, 'getEffectPalettes').mockResolvedValue(effectPalettesFixture)
    vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])
    return readyEditor()
  }

  it('sends no effect until it is turned on', async () => {
    const { editor, engine } = await effectEditor()

    void editor.run()

    expect(engine.lastRequest?.effect).toBeUndefined()
  })

  it('turning it on picks the first palette and its usual intensity', async () => {
    const { editor, engine } = await effectEditor()

    await editor.setEffectEnabled(true)
    void editor.run()

    expect(editor.effectPalette).toBe('ambar')
    expect(engine.lastRequest?.effect).toEqual({
      palette: 'ambar',
      intensity: 0.66,
      protect_subject: 0,
    })
  })

  it('sends the palette, intensity and an automatic spotlight, with whichever engine', async () => {
    const { editor, engine } = await effectEditor()
    await editor.setEffectEnabled(true)
    editor.selectEffectPalette('indigo')
    editor.effectFocus = true
    editor.preference = 'fast'

    void editor.run()

    expect(engine.lastRequest?.modelPreference).toBe('fast')
    expect(engine.lastRequest?.effect).toEqual({
      palette: 'indigo',
      intensity: 0.5,
      protect_subject: 0,
      foci: [{ size: 0.236, strength: 0.67, ratio: 1, color: '#ffffff' }],
    })
  })

  it('previews the effect on the input photo, with the spotlight on its face', async () => {
    vi.useFakeTimers()
    try {
      const render = vi.spyOn(api, 'renderEffect').mockResolvedValue(new Blob(['x']))
      vi.spyOn(api, 'suggestEffectFocus').mockResolvedValue({
        x: 0.3,
        y: 0.2,
        candidates: [],
      } as never)
      const { editor } = await effectEditor()
      await editor.setEffectEnabled(true)
      editor.effectFocus = true

      await vi.advanceTimersByTimeAsync(300)

      expect(render).toHaveBeenCalledTimes(1)
      const payload = render.mock.calls[0]![0]
      expect(payload.palette).toBe('ambar')
      expect(payload.foci?.[0]).toMatchObject({ x: 0.3, y: 0.2 })
      expect(editor.effectPreviewUrl).not.toBeNull()

      await editor.setEffectEnabled(false)
      await vi.advanceTimersByTimeAsync(300)
      expect(editor.effectPreviewUrl).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('turning it off sends nothing again', async () => {
    const { editor, engine } = await effectEditor()
    await editor.setEffectEnabled(true)
    await editor.setEffectEnabled(false)

    void editor.run()

    expect(engine.lastRequest?.effect).toBeUndefined()
  })

  it('repeat restores the effect of a history edit and continue does not', async () => {
    const { editor } = await effectEditor()
    vi.spyOn(api, 'fetchAssetFile').mockImplementation(async (asset) => imageFile(asset.filename))
    const output = {
      id: 'out-1',
      mime_type: 'image/png',
      width: 1200,
      height: 800,
      size_bytes: 1000,
      filename: 'resultado.png',
    }
    const generation = generationFixture({
      output,
      effect: {
        palette: 'indigo',
        intensity: 0.4,
        protect_subject: 1,
        foci: [{ size: 0.2, strength: 0.5, ratio: 1, color: '#ffffff' }],
      },
    })

    await editor.loadFromGeneration(generation, 'repeat')
    expect(editor.effectProtect).toBe(true)
    expect(editor.effect).toEqual({
      palette: 'indigo',
      intensity: 0.4,
      protect_subject: 1,
      foci: [{ size: 0.236, strength: 0.67, ratio: 1, color: '#ffffff' }],
    })

    await editor.loadFromGeneration(generation, 'continue')
    expect(editor.effect).toBeNull()
    expect(editor.effectProtect).toBe(false)
  })

  it('sends a saved palette as its three colours and its intensity', async () => {
    const { editor, engine } = await effectEditor()
    vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([savedPaletteFixture()])
    await useEffectsStore().load()
    await editor.setEffectEnabled(true)

    editor.selectEffectPalette('saved:mia-1')
    void editor.run()

    expect(editor.effectIntensity).toBe(0.55)
    expect(engine.lastRequest?.effect).toEqual({
      colors: { shadows: '#112233', midtones: '#aa5500', highlights: '#ffeedd' },
      intensity: 0.55,
      protect_subject: 0,
    })
  })

  it('repeat finds the saved palette behind an effect with own colours', async () => {
    const { editor } = await effectEditor()
    vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([savedPaletteFixture()])
    vi.spyOn(api, 'fetchAssetFile').mockImplementation(async (asset) => imageFile(asset.filename))
    const output = {
      id: 'out-1',
      mime_type: 'image/png',
      width: 1200,
      height: 800,
      size_bytes: 1000,
      filename: 'resultado.png',
    }
    const colors = { shadows: '#112233', midtones: '#aa5500', highlights: '#ffeedd' }

    await editor.loadFromGeneration(
      generationFixture({ output, effect: { colors, intensity: 0.55, protect_subject: 0 } }),
      'repeat',
    )
    expect(editor.effectPalette).toBe('saved:mia-1')
    expect(editor.loadNotice).toBeNull()

    await editor.loadFromGeneration(
      generationFixture({
        output,
        effect: { colors: { ...colors, midtones: '#000000' }, intensity: 0.5, protect_subject: 0 },
      }),
      'repeat',
    )
    expect(editor.effectEnabled).toBe(false)
    expect(editor.loadNotice).toContain('sin guardar')
  })
})
