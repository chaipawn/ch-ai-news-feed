import { useMemo, useSyncExternalStore } from "react"

export type Filters = {
  source: number | null
  tag: string | null
  q: string | null
}

export const NO_FILTERS: Filters = { source: null, tag: null, q: null }

export function useFeedAddress() {
  const search = useSyncExternalStore(
    subscribeToAddress,
    () => window.location.search
  )
  const filters = useMemo(() => toFilters(search), [search])
  return { filters, openFeedWith }
}

export function toSearchParams(filters: Filters) {
  return new URLSearchParams(
    Object.entries(filters)
      .filter(([, value]) => value !== null)
      .map(([name, value]) => [name, String(value)])
  )
}

function toFilters(search: string): Filters {
  const parameters = new URLSearchParams(search)
  return {
    source: Number(parameters.get("source")) || null,
    tag: parameters.get("tag") || null,
    q: parameters.get("q") || null,
  }
}

function openFeedWith(filters: Filters) {
  const parameters = toSearchParams(filters).toString()
  const search = parameters && `?${parameters}`
  if (search === window.location.search) return
  window.history.pushState(null, "", window.location.pathname + search)
  window.dispatchEvent(new PopStateEvent("popstate"))
}

function subscribeToAddress(onChange: () => void) {
  window.addEventListener("popstate", onChange)
  return () => window.removeEventListener("popstate", onChange)
}
