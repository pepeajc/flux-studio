import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import EditorView from '../EditorView.vue'
import {
  cloudFixture,
  imageFile,
  kleinBaseFixture,
  kleinFixture,
  loraFixture,
  modelFixture,
  scriptedEngine,
} from '@/__tests__/fixtures'
import { api } from '@/services/api'
import { EngineError } from '@/services/generation'
import { useEditorStore } from '@/stores/editor'
import { useModelsStore } from '@/stores/models'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

async function mountEditor(loras = [] as ReturnType<typeof loraFixture>[]) {
  vi.spyOn(api, 'getLoras').mockResolvedValue(loras)
  // Registry as the dev backend reports it: no model installed, simulated engine available.
  vi.spyOn(api, 'getModels').mockResolvedValue({
    simulated_engine_available: true,
    models: [modelFixture()],
  })
  await useModelsStore().load()
  const editor = useEditorStore()
  const engine = scriptedEngine()
  editor.engine = engine
  const wrapper = mount(EditorView, { global: { stubs: { RouterLink: true } } })
  return { wrapper, editor, engine }
}

async function loadAndDescribe(wrapper: Awaited<ReturnType<typeof mountEditor>>['wrapper']) {
  await useEditorStore().setImage(imageFile('foto.jpg', 'image/jpeg'))
  await wrapper.get('textarea').setValue('cambia el cielo por un atardecer')
}

const editButton = (wrapper: Awaited<ReturnType<typeof mountEditor>>['wrapper']) =>
  wrapper.findAll('button').find((b) => b.text() === 'Editar imagen')!

describe('EditorView', () => {
  it('starts with a drop zone and explains why it cannot edit yet', async () => {
    const { wrapper } = await mountEditor()

    expect(wrapper.text()).toContain('Suelta aquí una imagen')
    expect(editButton(wrapper).attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Carga una imagen para empezar.')
  })

  it('loads an image dropped on the stage', async () => {
    const { wrapper, editor } = await mountEditor()

    await wrapper.get('.stage').trigger('drop', {
      dataTransfer: { files: [imageFile('soltada.png')] },
    })
    await flushPromises()

    expect(editor.image?.file.name).toBe('soltada.png')
    expect(wrapper.text()).toContain('800 × 600 px')
  })

  it('shows why an image was rejected', async () => {
    const { wrapper, editor } = await mountEditor()

    await editor.setImage(new File(['x'], 'doc.pdf', { type: 'application/pdf' }))
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('Formato no admitido')
  })

  it('warns that the development engine is simulated', async () => {
    const { wrapper } = await mountEditor()

    expect(wrapper.text()).toContain('el resultado no es una edición real')
  })

  it('warns that the cloud engine sends the image away and caps the reference', async () => {
    vi.spyOn(api, 'getLoras').mockResolvedValue([])
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [cloudFixture()],
    })
    await useModelsStore().load()
    const editor = useEditorStore()
    editor.engine = scriptedEngine()
    const wrapper = mount(EditorView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()

    editor.preference = 'cloud'
    await flushPromises()

    expect(wrapper.text()).toContain('la imagen sale de este equipo')
    expect(wrapper.text()).toContain('menos de 512 px')
  })

  it('runs an edit with real step progress and can cancel it', async () => {
    const { wrapper, engine } = await mountEditor()
    await loadAndDescribe(wrapper)

    await wrapper.get('form').trigger('submit')
    engine.emit({ status: 'loading_model' })
    await flushPromises()
    expect(wrapper.text()).toContain('Cargando el modelo')
    expect(wrapper.find('progress').exists()).toBe(false) // no steps reported → no bar

    engine.emit({ status: 'running', step: 3, totalSteps: 10 })
    await flushPromises()
    expect(wrapper.text()).toContain('Paso 3 de 10')
    expect(wrapper.get('progress').attributes('value')).toBe('3')

    engine.emit({ status: 'saving', step: 10, totalSteps: 10 })
    await flushPromises()
    expect(wrapper.text()).toContain('Guardando el resultado')
    expect(wrapper.text()).not.toContain('Paso 10 de 10') // steps only mean progress while running

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Cancelar')!
      .trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Edición cancelada')
  })

  it('shows the comparison and a download once the edit is done', async () => {
    const { wrapper, engine } = await mountEditor()
    await loadAndDescribe(wrapper)

    await wrapper.get('form').trigger('submit')
    engine.succeed({ seed: 1234, durationMs: 3200 })
    await flushPromises()

    expect(wrapper.find('.compare').exists()).toBe(true)
    expect(wrapper.text()).toContain('Editada en 3,2 s con Motor de prueba, semilla 1234.')
    const download = wrapper.get('a[download]')
    expect(download.attributes('href')).toBe('http://api.test/assets/out-1?download=true')
  })

  it('reopens on the comparison when coming back with a finished edit', async () => {
    const { wrapper, engine } = await mountEditor()
    await loadAndDescribe(wrapper)
    await wrapper.get('form').trigger('submit')
    engine.succeed()
    await flushPromises()
    wrapper.unmount() // navigate away; the store keeps the result

    const again = mount(EditorView, { global: { stubs: { RouterLink: true } } })

    expect(again.find('.compare').exists()).toBe(true)
  })

  it('explains a failure with a specific fix and lets you retry', async () => {
    const { wrapper, engine } = await mountEditor()
    await loadAndDescribe(wrapper)

    await wrapper.get('form').trigger('submit')
    engine.fail(new EngineError('out_of_memory', 'No hay memoria suficiente.'))
    await flushPromises()

    expect(wrapper.text()).toContain('No hay memoria suficiente.')
    expect(wrapper.text()).toContain('prueba con Fast')

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Reintentar')!
      .trigger('click')
    expect(engine.runs).toBe(2)
  })

  it('locks the inputs while an edit runs', async () => {
    const { wrapper } = await mountEditor()
    await loadAndDescribe(wrapper)

    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('textarea').attributes('disabled')).toBeDefined()
    expect(editButton(wrapper).attributes('disabled')).toBeDefined()
  })
})

describe('EditorView LoRA section', () => {
  it('hides the section when there are no adapters', async () => {
    const { wrapper } = await mountEditor()
    await flushPromises()

    expect(wrapper.text()).not.toContain('Adaptador LoRA')
    expect(wrapper.find('#lora').exists()).toBe(false)
  })

  it('choosing an adapter fixes the engine and shows its intensity', async () => {
    vi.spyOn(api, 'getLoras').mockResolvedValue([loraFixture()])
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [kleinFixture(), kleinBaseFixture()],
    })
    await useModelsStore().load()
    const editor = useEditorStore()
    editor.engine = scriptedEngine()
    const wrapper = mount(EditorView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()

    expect(wrapper.find('#lora-scale').exists()).toBe(false)
    await wrapper.get('#lora').setValue('lora-1')

    expect(editor.loraId).toBe('lora-1')
    expect(wrapper.text()).toContain('FLUX.2 Klein Base 4B: lo fija el LoRA «Acuarelas»')
    expect(wrapper.text()).toContain('Rango 16')
    expect(wrapper.find('input[name="engine"]').exists()).toBe(false)

    await wrapper.get('#lora-scale').setValue('3')
    expect(editor.loraScale).toBe(2) // clamped to the backend maximum
  })

  it('explains the lock without a stray colon when the compatible engine is not installed', async () => {
    vi.spyOn(api, 'getLoras').mockResolvedValue([loraFixture()])
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [kleinFixture()],
    })
    await useModelsStore().load()
    const editor = useEditorStore()
    editor.engine = scriptedEngine()
    const wrapper = mount(EditorView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    await wrapper.get('#lora').setValue('lora-1')

    const text = wrapper.get('.notice.lock').text()
    expect(text).toContain('Lo fija el LoRA «Acuarelas»')
    expect(text).not.toContain('.:')
  })

  it('names the base of each adapter so it is not mistaken for an engine', async () => {
    const { wrapper } = await mountEditor([loraFixture({ dataset_name: 'Ángulo (Qwen)' })])
    await flushPromises()

    const option = wrapper.findAll('#lora option')[1]!
    expect(option.text()).toContain('Ángulo (Qwen) · sobre FLUX.2 Klein Base 4B')
  })

  it('explains the engine lock next to the selector and lets the user lift it', async () => {
    const { wrapper, editor } = await mountEditor([loraFixture()])
    await flushPromises()
    await wrapper.get('#lora').setValue('lora-1')

    const lock = wrapper.get('.notice.lock')
    expect(lock.text()).toMatch(/[Ll]o fija el LoRA/)
    await lock
      .findAll('button')
      .find((b) => b.text() === 'Quitar LoRA')!
      .trigger('click')

    expect(editor.loraId).toBeNull()
    expect(wrapper.find('.notice.lock').exists()).toBe(false)
    expect(wrapper.find('input[name="engine"]').exists()).toBe(true)
  })
})

describe('EditorView panel order', () => {
  it('puts the engine first and swaps instruction and LoRA for the angle picker', async () => {
    const { wrapper, editor } = await mountEditor([loraFixture()])
    await flushPromises()
    expect(wrapper.find('#lora').exists()).toBe(true)

    const fields = () => wrapper.findAll('.sidebar > .field').map((f) => f.find('.label').text())
    expect(fields().slice(0, 3)).toEqual(['Motor', 'Tamaño de trabajo', 'Instrucción'])

    editor.preference = 'angles'
    await flushPromises()
    expect(fields().slice(0, 3)).toEqual(['Motor', 'Tamaño de trabajo', 'Ángulo de cámara'])
    expect(wrapper.find('textarea').exists()).toBe(false)
    expect(wrapper.find('#lora').exists()).toBe(false)
  })

  it('lets the user cap the working copy', async () => {
    const { wrapper, editor } = await mountEditor()

    await wrapper.get('#working-side').setValue('1024')

    expect(editor.workingSideMode).toBe(1024)
  })
})
