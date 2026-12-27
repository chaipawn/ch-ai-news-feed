import { useQuery } from "@tanstack/react-query"

import type { components } from "@/app/api-types"

export type Article = components["schemas"]["Article"]
type ArticlePage = components["schemas"]["ArticlePage"]

export function useArticles() {
  return useQuery({ queryKey: ["articles"], queryFn: fetchArticles })
}

async function fetchArticles({
  signal,
}: {
  signal: AbortSignal
}): Promise<ArticlePage> {
  const response = await fetch("/api/articles", { signal })
  if (!response.ok) {
    throw new Error(`Listing articles failed with status ${response.status}`)
  }
  return response.json()
}
