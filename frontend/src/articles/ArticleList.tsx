import { useQueryClient } from "@tanstack/react-query"
import {
  CircleAlertIcon,
  LoaderCircleIcon,
  NewspaperIcon,
  SearchXIcon,
} from "lucide-react"
import { useState } from "react"

import { ArticleCard } from "@/articles/ArticleCard"
import { useArticles } from "@/articles/useArticles"
import { toSearchParams, type FeedFilters } from "@/articles/useFeedAddress"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"

type ArticleListProps = {
  filters: FeedFilters
  onSelectTag: (tag: string) => void
  onSelectSource: (source: number) => void
  onClearFilters: () => void
}

export function ArticleList({
  filters,
  onSelectTag,
  onSelectSource,
  onClearFilters,
}: ArticleListProps) {
  const queryClient = useQueryClient()
  const feed = useArticles(filters)
  const [firstAddedId, setFirstAddedId] = useState<number>()

  async function loadMore() {
    const { data, isSuccess } = await feed.fetchNextPage()
    if (isSuccess) setFirstAddedId(data.pages.at(-1)?.articles[0]?.id)
  }

  if (!feed.data) {
    return feed.isError ? (
      <LoadingFailed
        onRetry={() => queryClient.refetchQueries({ type: "active" })}
      />
    ) : (
      <LoadingArticles />
    )
  }

  const articles = feed.data.pages.flatMap((page) => page.articles)
  if (articles.length === 0) {
    const isFiltered = toSearchParams(filters).size > 0
    return isFiltered ? (
      <NoMatchingArticles onClearFilters={onClearFilters} />
    ) : (
      <NoArticlesYet />
    )
  }
  return (
    <>
      <ul className="flex flex-col gap-4">
        {articles.map((article) => (
          <li
            key={article.id}
            ref={article.id === firstAddedId ? focusTitleLink : undefined}
          >
            <ArticleCard
              article={article}
              onSelectTag={onSelectTag}
              onSelectSource={onSelectSource}
            />
          </li>
        ))}
      </ul>
      {feed.isFetchNextPageError && (
        <LoadingFailedAlert title="More articles couldn't be loaded" />
      )}
      {feed.hasNextPage && (
        <Button
          variant="outline"
          className="self-center"
          onClick={loadMore}
          pendingAnnouncement="Loading more articles"
        >
          {feed.isFetchNextPageError ? "Try again" : "Load more"}
          <LoaderCircleIcon
            data-icon="inline-end"
            className="hidden animate-spin in-data-pending:block"
          />
        </Button>
      )}
    </>
  )
}

function focusTitleLink(item: HTMLLIElement | null) {
  item?.querySelector("a")?.focus()
}

function LoadingArticles() {
  return (
    <>
      <p role="status" className="sr-only">
        Loading articles…
      </p>
      <Skeleton className="h-40" />
      <Skeleton className="h-40" />
      <Skeleton className="h-40" />
    </>
  )
}

function NoArticlesYet() {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <NewspaperIcon />
        </EmptyMedia>
        <EmptyTitle>No articles yet</EmptyTitle>
        <EmptyDescription>
          New articles will be listed here, newest first.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  )
}

function NoMatchingArticles({
  onClearFilters,
}: {
  onClearFilters: () => void
}) {
  return (
    <Empty role="status">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <SearchXIcon />
        </EmptyMedia>
        <EmptyTitle>No matching articles</EmptyTitle>
        <EmptyDescription>
          Every word and filter must match. Try fewer of them.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button variant="outline" onClick={onClearFilters}>
          Clear filters
        </Button>
      </EmptyContent>
    </Empty>
  )
}

function LoadingFailed({ onRetry }: { onRetry: () => Promise<unknown> }) {
  return (
    <div className="flex flex-col items-start gap-4">
      <LoadingFailedAlert title="Articles couldn't be loaded" />
      <Button variant="outline" onClick={onRetry}>
        Try again
      </Button>
    </div>
  )
}

function LoadingFailedAlert({ title }: { title: string }) {
  return (
    <Alert variant="destructive">
      <CircleAlertIcon />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        Check that the app is still running, then try again.
      </AlertDescription>
    </Alert>
  )
}
