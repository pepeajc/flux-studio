import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'

import { useRemote, type RemoteState } from '@/composables/useRemote'
import { jobIsActive } from '@/modules/lora/labels'
import { api, jobEventsUrl, toApiError } from '@/services/api'
import { openJobStream, type JobStream } from '@/services/jobStream'
import type {
  JobResponse,
  ServerErrorKind,
  TrainableBaseInfo,
  TrainingCreatePayload,
  TrainingResponse,
} from '@/types/api'

export const TRAININGS_PAGE_SIZE = 24

/** Consecutive stream errors (with no event in between) before giving up on the follow. */
const MAX_STREAM_ERRORS = 3

/**
 * Training runs, newest first. The oldest active run's job is followed over SSE, so progress
 * and terminal outcomes arrive without polling (the job queue is serial: at most one active).
 */
export const useTrainingsStore = defineStore('trainings', () => {
  const firstPage = useRemote(() => api.getTrainings(TRAININGS_PAGE_SIZE, 0))
  const bases = useRemote(() => api.getTrainableBases())

  /** Removed locally after a successful delete, so the list updates without a reload. */
  const removedIds = shallowRef<ReadonlySet<string>>(new Set())
  const deletingId = ref<string | null>(null)
  const deleteError = ref<string | null>(null)

  /** Live job snapshots from SSE, merged over the fetched page. */
  const liveJobs = shallowRef<Record<string, JobResponse>>({})

  const runs = computed(() => {
    const state = firstPage.state.value
    if (state.status !== 'success') return []
    const removed = removedIds.value
    const live = liveJobs.value
    return state.data.items
      .filter((run) => !removed.has(run.id))
      .map((run) => {
        const liveJob = live[run.job.id]
        return liveJob ? { ...run, job: liveJob } : run
      })
  })

  /** Screen state for AsyncState: the page status with every visible run. */
  const page = computed<RemoteState<TrainingResponse[]>>(() => {
    const state = firstPage.state.value
    return state.status === 'success' ? { status: 'success', data: runs.value } : state
  })

  const total = computed(() => {
    const state = firstPage.state.value
    if (state.status !== 'success') return 0
    const visible = state.data.items.filter((run) => !removedIds.value.has(run.id)).length
    return Math.max(state.data.total - removedIds.value.size, visible)
  })

  async function refresh() {
    removedIds.value = new Set()
    await firstPage.load()
    followActive()
  }

  // ---- Live progress: one SSE stream for the oldest queued/running run.

  let stream: JobStream | null = null
  let streamJobId: string | null = null
  let streamErrors = 0

  function closeStream() {
    stream?.close()
    stream = null
    streamJobId = null
    streamErrors = 0
  }

  function followActive() {
    const active = runs.value.find((run) => jobIsActive(run.job.status))
    if (!active) {
      closeStream()
      return
    }
    if (streamJobId === active.job.id) return

    closeStream()
    streamJobId = active.job.id
    stream = openJobStream(jobEventsUrl(active.job.id))
    stream.addEventListener('job', (event) => {
      streamErrors = 0
      const job = JSON.parse(event.data) as JobResponse
      liveJobs.value = { ...liveJobs.value, [job.id]: job }

      if (job.status === 'completed' || job.status === 'cancelled' || job.status === 'failed') {
        // Fetch authoritative state (checkpoint, adapter) and follow the next run.
        void (async () => {
          const rest = { ...liveJobs.value }
          delete rest[job.id]
          liveJobs.value = rest
          closeStream()
          await firstPage.load()
          followActive()
        })()
      }
    })
    // A blip is harmless (EventSource reconnects and the API resends the state); several
    // in a row mean the connection is gone: stop following and show the fetched state.
    stream.onerror = () => {
      streamErrors += 1
      if (streamErrors >= MAX_STREAM_ERRORS) closeStream()
    }
  }

  // ---- Launch and resume.

  const launching = ref(false)
  const launchError = ref<string | null>(null)

  /** Queues a run over a dataset. 409 when the base weights are missing. */
  async function launch(body: TrainingCreatePayload): Promise<boolean> {
    if (launching.value) return false
    launching.value = true
    launchError.value = null
    try {
      await api.createTraining(body)
      await refresh()
      return true
    } catch (error) {
      launchError.value = toApiError(error).message
      return false
    } finally {
      launching.value = false
    }
  }

  /** Continues a finished run from its latest checkpoint as a new run (same recipe). */
  async function resume(runId: string): Promise<boolean> {
    if (launching.value) return false
    launching.value = true
    launchError.value = null
    try {
      await api.resumeTraining(runId)
      await refresh()
      return true
    } catch (error) {
      launchError.value = toApiError(error).message
      return false
    } finally {
      launching.value = false
    }
  }

  /** Asks the API to cancel the active run; the `cancelled` SSE event settles the UI. */
  const cancellingId = ref<string | null>(null)
  const cancelError = ref<string | null>(null)

  async function cancel(runId: string) {
    if (cancellingId.value !== null) return
    const run = runs.value.find((item) => item.id === runId)
    if (!run) return
    cancellingId.value = runId
    cancelError.value = null
    try {
      await api.cancelJob(run.job.id)
    } catch (error) {
      cancelError.value = toApiError(error).message
    } finally {
      cancellingId.value = null
    }
  }

  /** Deletes one finished run with its adapter and checkpoints (API refuses with 409). */
  async function remove(runId: string) {
    if (deletingId.value !== null) return
    deletingId.value = runId
    deleteError.value = null
    try {
      await api.deleteTraining(runId)
      removedIds.value = new Set([...removedIds.value, runId])
    } catch (error) {
      deleteError.value = toApiError(error).message
    } finally {
      deletingId.value = null
    }
  }

  /** Label of a base id from the catalog, for rows and pickers. */
  function baseInfo(baseId: string): TrainableBaseInfo | null {
    const state = bases.state.value
    if (state.status !== 'success') return null
    return state.data.find((base) => base.id === baseId) ?? null
  }

  return {
    page,
    runs,
    total,
    baseList: bases.state,
    loadBases: bases.load,
    refresh,
    launching,
    launchError,
    launch,
    resume,
    cancellingId,
    cancelError,
    cancel,
    deletingId,
    deleteError,
    remove,
    baseInfo,
  }
})

/** Message shown next to a failed run, from its server error kind. */
export const trainingErrorHint: Partial<Record<ServerErrorKind, string>> = {
  out_of_memory: 'Cierra otras apps o baja la resolución del entrenamiento.',
  not_installed: 'Descarga los pesos de la base antes de entrenar.',
  invalid_input: 'Revisa los parámetros del entrenamiento.',
  interrupted: 'Vuelve a lanzarlo o reanúdalo desde el último checkpoint.',
}
