import { useInfiniteQuery } from "@tanstack/react-query"

import type { components } from "@/app/api-types"

export type Article = components["schemas"]["Article"]
type ArticlePage = components["schemas"]["ArticlePage"]

export function useArticles() {
  return useInfiniteQuery({
    queryKey: ["articles"],
    queryFn: ({ pageParam, signal }) => fetchArticles(pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (page: ArticlePage) => page.next_cursor,
  })
}

async function fetchArticles(
  cursor: string | null,
  signal: AbortSignal
): Promise<ArticlePage> {
  const parameters = cursor ? `?${new URLSearchParams({ cursor })}` : ""
  const response = await fetch(`/api/articles${parameters}`, { signal })
  if (!response.ok) {
    throw new Error(`Listing articles failed with status ${response.status}`)
  }
  return response.json()
}
