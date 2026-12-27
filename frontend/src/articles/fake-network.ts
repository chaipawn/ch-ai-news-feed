import { afterEach, beforeEach, vi } from "vitest"

import type { components } from "@/app/api-types"

type Article = components["schemas"]["Article"]
type SourceRef = components["schemas"]["SourceRef"]
type Answer = (url: string) => Promise<Response>

export const ARTICLE: Article = {
  id: 1,
  source: { id: 1, name: "Morning News" },
  url: "https://www.news.example/a/1",
  canonical_url: null,
  title: "Any title",
  excerpt: null,
  published_at: null,
  updated_at: null,
  author: null,
  section: null,
  tags: [],
  image_url: null,
  custom: {},
  first_seen_at: "2026-12-26T12:00:00Z",
}

export const articlesRequest = vi.fn<Answer>()
export const sourcesRequest = vi.fn<Answer>()

export function setUpFakeNetwork() {
  beforeEach(() => {
    sourcesRequest.mockImplementation(async () => sourcesOf())
    vi.stubGlobal("fetch", (url: string) =>
      url === "/api/article-sources"
        ? sourcesRequest(url)
        : articlesRequest(url)
    )
  })

  afterEach(() => {
    articlesRequest.mockReset()
    sourcesRequest.mockReset()
    vi.unstubAllGlobals()
  })
}

export function sourcesOf(...sources: SourceRef[]) {
  return Response.json(sources)
}

export function pageOf(...articles: Article[]) {
  return Response.json({ articles, next_cursor: null })
}

export function pageBefore(nextCursor: string, ...articles: Article[]) {
  return Response.json({ articles, next_cursor: nextCursor })
}

export function serverError() {
  return Response.json(
    { error: { code: "internal_error", message: "Something broke." } },
    { status: 500 }
  )
}
