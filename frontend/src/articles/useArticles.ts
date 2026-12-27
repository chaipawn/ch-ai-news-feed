import { useInfiniteQuery, useQuery } from "@tanstack/react-query"

import type { components } from "@/app/api-types"
import { toSearchParams, type FeedFilters } from "@/articles/useFeedAddress"

export type Article = components["schemas"]["Article"]
export type SourceRef = components["schemas"]["SourceRef"]
type ArticlePage = components["schemas"]["ArticlePage"]

export function useArticles(filters: FeedFilters) {
  return useInfiniteQuery({
    queryKey: ["articles", filters],
    queryFn: ({ pageParam, signal }) => {
      const parameters = toSearchParams(filters)
      if (pageParam) parameters.set("cursor", pageParam)
      const query = parameters.size > 0 ? `?${parameters}` : ""
      return fetchJson<ArticlePage>(`/api/articles${query}`, signal)
    },
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
  })
}

export function useSources() {
  return useQuery({
    queryKey: ["article-sources"],
    queryFn: ({ signal }) =>
      fetchJson<SourceRef[]>("/api/article-sources", signal),
  })
}

async function fetchJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) {
    throw new Error(`${url} answered with status ${response.status}`)
  }
  return response.json()
}
