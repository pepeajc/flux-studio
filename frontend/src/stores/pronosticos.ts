import { computed, nextTick, ref, watch } from 'vue'
import { defineStore } from 'pinia'

import { useRemote } from '@/composables/useRemote'
import { api, toApiError } from '@/services/api'
import type {
  PronosticoAspect,
  PronosticoBatch,
  PronosticoRenderPayload,
  PronosticoSplit,
  PronosticoTeam,
} from '@/types/api'

// The default matchup: the two most recognisable teams, when their logos are installed.
const PREFERRED_LEFT = 'los-angeles-lakers'
const PREFERRED_RIGHT = 'boston-celtics'
// Text changes (typing, sliders) wait a moment before re-rendering, so a drag is not one request
// per pixel.
const TEXT_RENDER_DELAY_MS = 250

/**
 * Pronósticos: pick two teams, a format, a split style and optional background colours, then
 * render on demand.
 *
 * Nothing is persisted: the preview is an object URL made from the PNG the API returns, and
 * the download reuses that same blob. Every change re-renders (with a request guard so only the
 * latest result wins). Background colours start at the team defaults and are only sent when the
 * user changes them, so the backend keeps adjusting low-contrast pairs by itself.
 */
export const usePronosticosStore = defineStore('pronosticos', () => {
  const teamsRemote = useRemote(() => api.getPronosticoTeams())

  const left = ref<string | null>(null)
  const right = ref<string | null>(null)
  const aspect = ref<PronosticoAspect>('16:9')
  const split = ref<PronosticoSplit>('diagonal')
  /** Each side fades from a lighter top to a darker bottom around its colour. */
  const gradient = ref(false)
  const leftColor = ref('#000000')
  const rightColor = ref('#000000')
  /** Optional free text in the centre (e.g. «VS» and a date). Empty means no text. */
  const text = ref('')
  /** Size in % of the base size; offsets in % of the width/height from the centre. */
  const textSize = ref(100)
  const textX = ref(0)
  const textY = ref(0)
  const textColor = ref('#ffffff')

  const previewUrl = ref<string | null>(null)
  const rendering = ref(false)
  const renderError = ref<string | null>(null)

  let latestRequest = 0
  let loading = false

  const catalog = computed(() =>
    teamsRemote.state.value.status === 'success' ? teamsRemote.state.value.data : null,
  )
  const aspects = computed(() => catalog.value?.aspects ?? [])
  const splits = computed(() => catalog.value?.splits ?? [])
  const availableTeams = computed<PronosticoTeam[]>(
    () => catalog.value?.teams.filter((team) => team.has_logo) ?? [],
  )
  const selectedAspect = computed(
    () => aspects.value.find((item) => item.id === aspect.value) ?? null,
  )
  const canRender = computed(() =>
    Boolean(left.value && right.value && left.value !== right.value && selectedAspect.value),
  )

  function teamColor(slug: string | null): string | null {
    if (slug === null) return null
    return catalog.value?.teams.find((team) => team.slug === slug)?.bg ?? null
  }

  /** Team changes start from that team's colour again (no stale custom colour). */
  function syncColors() {
    const leftBg = teamColor(left.value)
    const rightBg = teamColor(right.value)
    if (leftBg !== null) leftColor.value = leftBg
    if (rightBg !== null) rightColor.value = rightBg
  }

  function resetColors() {
    syncColors()
  }

  /** Text fields for the API (`text: null` when there is no text). */
  function textPayload() {
    const value = text.value.trim()
    return {
      text: value === '' ? null : value,
      text_size: textSize.value / 100,
      text_x: textX.value / 100,
      text_y: textY.value / 100,
      text_color: textColor.value,
    }
  }

  function resetTextPosition() {
    textSize.value = 100
    textX.value = 0
    textY.value = 0
  }

  function releasePreview() {
    if (previewUrl.value !== null) URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = null
  }

  /** First load: keep a valid selection, or start from the preferred matchup. */
  function pickDefaults() {
    const available = availableTeams.value
    if (available.length < 2) return

    const isAvailable = (slug: string | null) =>
      slug !== null && available.some((team) => team.slug === slug)

    if (!isAvailable(left.value)) {
      left.value =
        available.find((team) => team.slug === PREFERRED_LEFT)?.slug ?? available[0]!.slug
    }
    if (!isAvailable(right.value) || right.value === left.value) {
      right.value =
        available.find((team) => team.slug === PREFERRED_RIGHT && team.slug !== left.value)?.slug ??
        available.find((team) => team.slug !== left.value)?.slug ??
        null
    }
  }

  async function load() {
    loading = true
    try {
      await teamsRemote.load()
      pickDefaults()
      // Let the watchers from `pickDefaults` settle before deciding whether a render is still
      // needed: on a revisit the selection is unchanged, so the watchers will not fire.
      await nextTick()
    } finally {
      loading = false
    }
    if (canRender.value && previewUrl.value === null) await render()
  }

  async function render() {
    if (!canRender.value || left.value === null || right.value === null) {
      releasePreview()
      return
    }

    const payload: PronosticoRenderPayload = {
      left: left.value,
      right: right.value,
      aspect: aspect.value,
      split: split.value,
      gradient: gradient.value,
      ...textPayload(),
    }
    const leftDefault = teamColor(left.value)
    if (leftDefault === null || leftColor.value.toLowerCase() !== leftDefault.toLowerCase()) {
      payload.left_color = leftColor.value
    }
    const rightDefault = teamColor(right.value)
    if (rightDefault === null || rightColor.value.toLowerCase() !== rightDefault.toLowerCase()) {
      payload.right_color = rightColor.value
    }

    const request = ++latestRequest
    rendering.value = true
    renderError.value = null
    try {
      const blob = await api.renderPronostico(payload)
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

  function swap() {
    const previous = left.value
    left.value = right.value
    right.value = previous
  }

  // Batch (B-38): every pair of the chosen teams, rendered in the background into a ZIP.
  const mode = ref<'single' | 'batch'>('single')
  const batchTeams = ref<string[]>([])
  const batch = ref<PronosticoBatch | null>(null)
  const batchError = ref<string | null>(null)
  const batchDownloading = ref(false)
  let pollTimer: ReturnType<typeof setTimeout> | null = null

  /** Also render each pair the other way round (home/away). */
  const bothOrders = ref(false)
  const batchPairs = computed(() => {
    const n = batchTeams.value.length
    return bothOrders.value ? n * (n - 1) : (n * (n - 1)) / 2
  })
  const batchRunning = computed(() => batch.value?.status === 'running')

  function toggleBatchTeam(slug: string) {
    batchTeams.value = batchTeams.value.includes(slug)
      ? batchTeams.value.filter((item) => item !== slug)
      : [...batchTeams.value, slug]
  }

  function selectAllBatchTeams(all: boolean) {
    batchTeams.value = all ? availableTeams.value.map((team) => team.slug) : []
  }

  function stopPolling() {
    if (pollTimer !== null) clearTimeout(pollTimer)
    pollTimer = null
  }

  async function poll(id: string) {
    try {
      batch.value = await api.getPronosticoBatch(id)
    } catch (error) {
      batchError.value = toApiError(error).message
      batch.value = null
      return
    }
    if (batch.value.status === 'failed') batchError.value = batch.value.error ?? 'El lote falló.'
    if (batch.value.status === 'running') pollTimer = setTimeout(() => void poll(id), 500)
  }

  async function startBatch() {
    if (batchTeams.value.length < 2 || batchRunning.value) return
    stopPolling()
    batchError.value = null
    try {
      batch.value = await api.startPronosticoBatch({
        teams: [...batchTeams.value],
        aspect: aspect.value,
        split: split.value,
        gradient: gradient.value,
        both_orders: bothOrders.value,
        ...textPayload(),
      })
    } catch (error) {
      batch.value = null
      batchError.value = toApiError(error).message
      return
    }
    pollTimer = setTimeout(() => void poll(batch.value!.id), 500)
  }

  /** Cancels the running batch; polling goes on until the server reports it stopped. */
  async function cancelBatch() {
    const current = batch.value
    if (!current) return
    try {
      await api.discardPronosticoBatch(current.id)
    } catch (error) {
      batchError.value = toApiError(error).message
      return
    }
    stopPolling()
    await poll(current.id)
  }

  /** Back on the screen with a batch still running: follow it again. */
  function resumeBatch() {
    if (batch.value?.status === 'running' && pollTimer === null) void poll(batch.value.id)
  }

  /** Downloads the finished ZIP; returns the blob (the view saves it) or null on failure. */
  async function downloadBatch(): Promise<Blob | null> {
    const current = batch.value
    if (!current || current.status !== 'completed') return null
    batchDownloading.value = true
    batchError.value = null
    try {
      return await api.downloadPronosticoBatch(current.id)
    } catch (error) {
      batchError.value = toApiError(error).message
      return null
    } finally {
      batchDownloading.value = false
    }
  }

  /** Stops following the batch when leaving the screen (the server keeps working on it). */
  function release() {
    stopPolling()
    if (textTimer !== null) clearTimeout(textTimer)
    textTimer = null
    releasePreview()
  }

  let textTimer: ReturnType<typeof setTimeout> | null = null
  watch([text, textSize, textX, textY, textColor], () => {
    if (textTimer !== null) clearTimeout(textTimer)
    textTimer = setTimeout(() => {
      textTimer = null
      if (!loading) void render()
    }, TEXT_RENDER_DELAY_MS)
  })

  watch([left, right], syncColors)
  watch([left, right, aspect, split, gradient, leftColor, rightColor], () => {
    if (!loading) void render()
  })

  return {
    teams: teamsRemote.state,
    load,
    left,
    right,
    aspect,
    split,
    gradient,
    leftColor,
    rightColor,
    text,
    textSize,
    textX,
    textY,
    textColor,
    resetTextPosition,
    aspects,
    splits,
    availableTeams,
    selectedAspect,
    canRender,
    previewUrl,
    rendering,
    renderError,
    render,
    swap,
    resetColors,
    releasePreview,
    mode,
    batchTeams,
    bothOrders,
    batch,
    batchError,
    batchDownloading,
    batchPairs,
    batchRunning,
    toggleBatchTeam,
    selectAllBatchTeams,
    startBatch,
    cancelBatch,
    resumeBatch,
    downloadBatch,
    release,
  }
})
