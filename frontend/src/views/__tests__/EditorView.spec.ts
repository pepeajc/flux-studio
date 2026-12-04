import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import EditorView from '../EditorView.vue'
import { imageFile, scriptedEngine } from '@/__tests__/fixtures'
import { EngineError } from '@/services/generation'
import { useEditorStore } from '@/stores/editor'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

function mountEditor() {
  const editor = useEditorStore()
  const engine = scriptedEngine()
  editor.engine = engine
  const wrapper = mount(EditorView, { global: { stubs: { RouterLink: true } } })
  return { wrapper, editor, engine }
}

async function loadAndDescribe(wrapper: ReturnType<typeof mountEditor>['wrapper']) {
  await useEditorStore().setImage(imageFile('foto.jpg', 'image/jpeg'))
  await wrapper.get('textarea').setValue('cambia el cielo por un atardecer')
}

const editButton = (wrapper: ReturnType<typeof mountEditor>['wrapper']) =>
  wrapper.findAll('button').find((b) => b.text() === 'Editar imagen')!

describe('EditorView', () => {
  it('starts with a drop zone and explains why it cannot edit yet', () => {
    const { wrapper } = mountEditor()

    expect(wrapper.text()).toContain('Suelta aquí una imagen')
    expect(editButton(wrapper).attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Carga una imagen para empezar.')
  })

  it('loads an image dropped on the stage', async () => {
    const { wrapper, editor } = mountEditor()

    await wrapper.get('.stage').trigger('drop', {
      dataTransfer: { files: [imageFile('soltada.png')] },
    })
    await flushPromises()

    expect(editor.image?.file.name).toBe('soltada.png')
    expect(wrapper.text()).toContain('800 × 600 px')
  })

  it('shows why an image was rejected', async () => {
    const { wrapper, editor } = mountEditor()

    await editor.setImage(new File(['x'], 'doc.pdf', { type: 'application/pdf' }))
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('Formato no admitido')
  })

  it('warns that the development engine is simulated', () => {
    const { wrapper } = mountEditor()

    expect(wrapper.text()).toContain('el resultado no es una edición real')
  })

  it('runs an edit with real step progress and can cancel it', async () => {
    const { wrapper, engine } = mountEditor()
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

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Cancelar')!
      .trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Edición cancelada')
  })

  it('shows the comparison and a download once the edit is done', async () => {
    const { wrapper, engine } = mountEditor()
    await loadAndDescribe(wrapper)

    await wrapper.get('form').trigger('submit')
    engine.succeed({ seed: 1234, durationMs: 3200 })
    await flushPromises()

    expect(wrapper.find('.compare').exists()).toBe(true)
    expect(wrapper.text()).toContain('Editada en 3,2 s con Motor de prueba, semilla 1234.')
    const download = wrapper.get('a[download]')
    expect(download.attributes('download')).toBe('foto-editada.png')
    expect(download.attributes('href')).toMatch(/^blob:/)
  })

  it('reopens on the comparison when coming back with a finished edit', async () => {
    const { wrapper, engine } = mountEditor()
    await loadAndDescribe(wrapper)
    await wrapper.get('form').trigger('submit')
    engine.succeed()
    await flushPromises()
    wrapper.unmount() // navigate away; the store keeps the result

    const again = mount(EditorView, { global: { stubs: { RouterLink: true } } })

    expect(again.find('.compare').exists()).toBe(true)
  })

  it('explains a failure with a specific fix and lets you retry', async () => {
    const { wrapper, engine } = mountEditor()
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
    const { wrapper } = mountEditor()
    await loadAndDescribe(wrapper)

    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.get('textarea').attributes('disabled')).toBeDefined()
    expect(editButton(wrapper).attributes('disabled')).toBeDefined()
  })
})
