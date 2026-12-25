import { onScopeDispose, reactive } from 'vue'
import { isApiRequestCancellation } from './api.js'

export const HISTORY_PAGE_SIZE = 15
export const HISTORY_ROW_HEIGHT = 58
const normalizePageSize = value => Math.max(1, Math.min(50, Math.floor(Number(value) || HISTORY_PAGE_SIZE)))
export const calculateHistoryPageSize = height => normalizePageSize(Math.max(1, Math.floor(height / HISTORY_ROW_HEIGHT)))
export const historyPageCount = (total, pageSize = HISTORY_PAGE_SIZE) => Math.max(1, Math.ceil(total / normalizePageSize(pageSize)))

export function useHistoryPagination() {
  const state = reactive({ page: 1, pageSize: HISTORY_PAGE_SIZE, total: 0, data: null, loading: false, error: '', scrollRevision: 0 })
  let active
  let activePageSize
  let lastRead
  let retryRequest
  let retrying = false

  function cancel() {
    const previous = active
    active = undefined
    previous?.abort()
    state.loading = false
    retryRequest = undefined
    retrying = false
    lastRead = undefined
  }

  function reset() {
    cancel()
    Object.assign(state, { page: 1, total: 0, data: null, error: '' })
    state.scrollRevision++
  }

  async function load(read, { page = state.page, scroll = false, pageSize = state.pageSize, retry = false } = {}) {
    active?.abort()
    const request = new AbortController()
    active = request
    const nextSize = normalizePageSize(pageSize)
    activePageSize = nextSize
    lastRead = read
    retryRequest = undefined
    retrying = retry
    state.loading = true
    state.error = ''
    const owns = () => active === request
    let nextPage = page
    try {
      let response = await read(nextPage, request.signal, nextSize)
      if (!owns()) return
      while (nextPage > historyPageCount(response?.total || 0, nextSize)) {
        nextPage = historyPageCount(response?.total || 0, nextSize)
        response = await read(nextPage, request.signal, nextSize)
        if (!owns()) return
      }
      const shouldScroll = scroll || nextPage !== state.page
      Object.assign(state, { data: response, page: nextPage, pageSize: nextSize, total: response?.total || 0 })
      if (shouldScroll) state.scrollRevision++
      return response
    } catch (cause) {
      if (owns() && !isApiRequestCancellation(cause)) {
        state.error = cause?.message || '读取记录失败'
        retryRequest = () => load(read, { page, scroll, pageSize: nextSize, retry: true })
      }
    } finally {
      if (owns()) {
        active = undefined
        retrying = false
        state.loading = false
      }
    }
  }

  function changePageSize(value) {
    // An error banner changes the measured height without changing the user's page.
    if (state.error || retrying) return
    const pageSize = normalizePageSize(value)
    if (pageSize === state.pageSize && (!state.loading || activePageSize === pageSize)) return
    if (lastRead) return load(lastRead, { page: state.page, scroll: true, pageSize })
    if (!state.data) state.pageSize = pageSize
  }

  onScopeDispose(cancel)
  return { state, load, cancel, reset, changePageSize, retry: () => retryRequest?.() }
}
