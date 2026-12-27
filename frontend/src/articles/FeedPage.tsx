import { CircleAlertIcon, LoaderCircleIcon, NewspaperIcon } from "lucide-react"
import { useState } from "react"

import { ArticleCard } from "@/articles/ArticleCard"
import { useArticles } from "@/articles/useArticles"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"

export function FeedPage() {
  const feed = useArticles()
  const [firstAddedId, setFirstAddedId] = useState<number>()

  async function loadMore() {
    const { data, isSuccess } = await feed.fetchNextPage()
    if (isSuccess) setFirstAddedId(data.pages.at(-1)?.articles[0]?.id)
  }

  if (!feed.data) {
    return feed.isError ? (
      <LoadingFailed onRetry={() => feed.refetch()} />
    ) : (
      <LoadingArticles />
    )
  }

  const articles = feed.data.pages.flatMap((page) => page.articles)
  if (articles.length === 0) return <NoArticlesYet />
  return (
    <>
      <ul className="flex flex-col gap-4">
        {articles.map((article) => (
          <li
            key={article.id}
            ref={article.id === firstAddedId ? focusTitleLink : undefined}
          >
            <ArticleCard article={article} />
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
