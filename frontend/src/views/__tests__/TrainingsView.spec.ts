import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import TrainingsView from '../TrainingsView.vue'
import {
  datasetFixture,
  jobFixture,
  trainingFixture,
  trainableBaseEditFixture,
  trainableBaseFixture,
} from '@/__tests__/fixtures'
import { openJobStream, type JobStream } from '@/services/jobStream'
import { api, apiBaseUrl, ApiError } from '@/services/api'
import { jobIsActive, trainingStatus } from '@/modules/lora/labels'
import type { JobResponse, TrainingResponse } from '@/types/api'

vi.mock('@/services/jobStream', () => ({
  openJobStream: vi.fn<(url: string) => JobStream>(),
}))

const openStream = vi.mocked(openJobStream)

interface FakeStream {
  stream: JobStream
  emit: (job: JobResponse) => void
}

/** Controllable EventSource fake: tests emit `job` events as the API would. */
function fakeStream(): FakeStream {
  const listeners: Record<string, ((event: MessageEvent<string>) => void)[]> = {}
  return {
    stream: {
      addEventListener: (type, listener) => {
        listeners[type] = [...(listeners[type] ?? []), listener]
      },
      onerror: null,
      close: vi.fn<() => void>(),
    },
    emit: (job) => {
      for (const listener of listeners['job'] ?? []) {
        listener({ data: JSON.stringify(job) } as MessageEvent<string>)
      }
    },
  }
}

function page(items: TrainingResponse[], total = items.length, offset = 0) {
  return { items, total, limit: 24, offset }
}

const streams: FakeStream[] = []
const lastStream = () => streams[streams.length - 1]!

beforeEach(() => {
  setActivePinia(createPinia())
  streams.length = 0
  openStream.mockImplementation(() => {
    const fake = fakeStream()
    streams.push(fake)
    return fake.stream
  })
})

afterEach(() => {
  vi.restoreAllMocks()
})

async function mountView(
  overrides: {
    trainings?: TrainingResponse[]
    trainingsAfter?: TrainingResponse[]
    datasetMode?: 'txt2img' | 'edit'
  } = {},
) {
  const getTrainings = vi.spyOn(api, 'getTrainings')
  if (overrides.trainingsAfter) {
    getTrainings
      .mockResolvedValueOnce(page(overrides.trainings ?? []))
      .mockResolvedValue(page(overrides.trainingsAfter))
  } else {
    getTrainings.mockResolvedValue(page(overrides.trainings ?? []))
  }
  vi.spyOn(api, 'getTrainableBases').mockResolvedValue([
    trainableBaseFixture,
    trainableBaseEditFixture,
  ])
  vi.spyOn(api, 'getDatasets').mockResolvedValue({
    items: [datasetFixture({ mode: overrides.datasetMode ?? 'txt2img' })],
    total: 1,
    limit: 24,
    offset: 0,
  })

  const wrapper = mount(TrainingsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

describe('TrainingsView', () => {
  it('explains the flow when there is nothing yet', async () => {
    expect((await mountView()).text()).toContain('Aún no hay entrenamientos')
  })

  it('shows each run with its dataset, base, recipe, status and adapter', async () => {
    const wrapper = await mountView({
      trainings: [
        trainingFixture({
          job: { ...trainingFixture().job, status: 'completed' },
          latest_checkpoint: { step: 50 },
          adapter: {
            id: 'adapter-1',
            base_model: 'flux2-klein-4b',
            base_revision: 'e7b7dc27f91deacad38e78976d1f2b499d76a294',
            mode: 'txt2img',
            rank: 16,
            size_bytes: 67_000_000,
            license: 'Apache-2.0',
            created_at: '2026-12-07T10:05:00+00:00',
          },
        }),
      ],
    })
    const text = wrapper.text()

    expect(text).toContain('retratos estudio')
    expect(text).toContain('FLUX.2 Klein 4B (destilado)')
    expect(text).toContain('rank 16')
    expect(text).toContain('Completado')
    expect(text).toContain('Checkpoint en el paso 50')
    expect(text).toContain('Adaptador listo')
    expect(text).toContain('Apache-2.0')
  })

  it('shows live progress from the SSE stream', async () => {
    const getTrainings = vi
      .spyOn(api, 'getTrainings')
      .mockResolvedValueOnce(
        page([trainingFixture({ job: { ...trainingFixture().job, status: 'running' } })]),
      )
      .mockResolvedValueOnce(
        page([trainingFixture({ job: { ...trainingFixture().job, status: 'completed' } })]),
      )

    const wrapper = await mountView()
    expect(openStream).toHaveBeenCalledWith(`${apiBaseUrl}/jobs/job-1/events`)
    expect(getTrainings).toHaveBeenCalledTimes(1)

    lastStream().emit({ ...trainingFixture().job, status: 'running', step: 3, total_steps: 10 })
    await flushPromises()
    expect(wrapper.text()).toContain('paso 3/10')

    lastStream().emit({ ...trainingFixture().job, status: 'completed' })
    await flushPromises()
    expect(getTrainings).toHaveBeenCalledTimes(2) // the terminal event reloads the page
    expect(wrapper.text()).toContain('Completado')
    expect(lastStream().stream.close).toHaveBeenCalled()
  })

  it('stops following after several stream errors', async () => {
    await mountView({
      trainings: [trainingFixture({ job: { ...trainingFixture().job, status: 'running' } })],
    })

    for (let i = 0; i < 3; i += 1) lastStream().stream.onerror?.(new Event('error'))
    expect(lastStream().stream.close).toHaveBeenCalled()
  })

  it('cancels the active run and explains interrupted runs', async () => {
    const cancelJob = vi
      .spyOn(api, 'cancelJob')
      .mockResolvedValue({ ...trainingFixture().job, status: 'cancelled' })

    const wrapper = await mountView({
      trainings: [
        trainingFixture(),
        trainingFixture({
          id: 'run-2',
          job: {
            ...trainingFixture().job,
            id: 'job-2',
            status: 'failed',
            error: { kind: 'interrupted', message: 'La aplicación se cerró antes de terminar.' },
          },
        }),
      ],
    })
    expect(wrapper.text()).toContain('Interrumpido')
    expect(wrapper.text()).toContain('reanúdalo desde el último checkpoint')

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Cancelar')!
      .trigger('click')
    await flushPromises()
    expect(cancelJob).toHaveBeenCalledWith('job-1')
  })

  it('resumes a completed run that has a checkpoint', async () => {
    const resumeTraining = vi
      .spyOn(api, 'resumeTraining')
      .mockResolvedValue(trainingFixture({ id: 'run-2' }))

    const wrapper = await mountView({
      trainings: [
        trainingFixture({
          job: { ...trainingFixture().job, status: 'completed' },
          latest_checkpoint: { step: 50 },
        }),
      ],
      trainingsAfter: [trainingFixture({ id: 'run-2' })],
    })
    expect(wrapper.text()).toContain('Reanudar')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Reanudar')!
      .trigger('click')
    await flushPromises()

    expect(resumeTraining).toHaveBeenCalledWith('run-1')
    // The resumed run appears queued, fresh from the API.
    expect(wrapper.text()).toContain('En cola')
  })

  it('does not offer resume without a checkpoint', async () => {
    const wrapper = await mountView({
      trainings: [trainingFixture({ job: { ...trainingFixture().job, status: 'completed' } })],
    })

    expect(wrapper.findAll('button').some((b) => b.text() === 'Reanudar')).toBe(false)
  })

  it('deletes a finished run after confirming', async () => {
    const deleteTraining = vi.spyOn(api, 'deleteTraining').mockResolvedValue({ deleted: 1 })

    const wrapper = await mountView({
      trainings: [trainingFixture({ job: { ...trainingFixture().job, status: 'completed' } })],
    })
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Borrar')!
      .trigger('click')
    expect(deleteTraining).not.toHaveBeenCalled()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar')!
      .trigger('click')
    await flushPromises()

    expect(deleteTraining).toHaveBeenCalledWith('run-1')
    expect(wrapper.text()).toContain('Aún no hay entrenamientos')
  })
})

describe('trainingStatus and jobIsActive', () => {
  it.each([
    ['queued', 'En cola'],
    ['preparing', 'Preparando'],
    ['loading_model', 'Cargando el modelo'],
    ['running', 'Entrenando'],
    ['saving', 'Guardando'],
    ['completed', 'Completado'],
    ['cancelled', 'Cancelado'],
  ] as const)('%s shows as %s', (status, label) => {
    expect(trainingStatus(trainingFixture({ job: jobFixture({ status }) })).label).toBe(label)
  })

  it('marks model loading and saving as active, so the run can be cancelled', () => {
    expect(jobIsActive('loading_model')).toBe(true)
    expect(jobIsActive('saving')).toBe(true)
    expect(jobIsActive('completed')).toBe(false)
  })
})

describe('TrainingsView · launch', () => {
  it('launches with the backend defaults and reloads', async () => {
    const createTraining = vi.spyOn(api, 'createTraining').mockResolvedValue(trainingFixture())

    const wrapper = await mountView({ trainings: [], trainingsAfter: [trainingFixture()] })
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Nuevo entrenamiento')!
      .trigger('click')
    await wrapper.get('#launch-dataset').setValue('ds-1')
    await wrapper.find('input[value="flux2-klein-4b"]').setValue()
    await wrapper.get('form.launch').trigger('submit')
    await flushPromises()

    expect(createTraining).toHaveBeenCalledWith({
      dataset_id: 'ds-1',
      base_model: 'flux2-klein-4b',
      rank: 16,
      learning_rate: 0.0001,
      num_epochs: 100,
      batch_size: 1,
      max_resolution: 512,
      seed: null,
      save_frequency: 50,
    })
    expect(wrapper.text()).toContain('1 entrenamiento')
  })

  it('filters the bases of an edit dataset and sends the seed when set', async () => {
    const createTraining = vi
      .spyOn(api, 'createTraining')
      .mockResolvedValue(trainingFixture({ mode: 'edit', base_model: 'flux2-klein-base-4b' }))

    const wrapper = await mountView({ trainings: [], datasetMode: 'edit' })
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Nuevo entrenamiento')!
      .trigger('click')
    await wrapper.get('#launch-dataset').setValue('ds-1')
    await flushPromises()
    // An edit dataset only offers the base that supports editing.
    expect(wrapper.find('input[value="flux2-klein-4b"]').exists()).toBe(false)
    expect(wrapper.find('input[value="flux2-klein-base-4b"]').exists()).toBe(true)
    await wrapper.find('input[value="flux2-klein-base-4b"]').setValue()
    await wrapper.get('#launch-seed').setValue('42')
    await wrapper.get('form.launch').trigger('submit')
    await flushPromises()

    const payload = createTraining.mock.calls[0]![0]
    expect(payload.base_model).toBe('flux2-klein-base-4b')
    expect(payload.seed).toBe(42)
  })

  it('shows the API message when the weights are missing', async () => {
    vi.spyOn(api, 'createTraining').mockRejectedValue(
      new ApiError('http', 'Los pesos del base no están instalados.', 409),
    )

    const wrapper = await mountView({ trainings: [] })
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Nuevo entrenamiento')!
      .trigger('click')
    await wrapper.get('#launch-dataset').setValue('ds-1')
    await wrapper.find('input[value="flux2-klein-4b"]').setValue()
    await wrapper.get('form.launch').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('no están instalados')
  })
})
