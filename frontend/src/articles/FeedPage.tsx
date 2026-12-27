import { CircleAlertIcon, NewspaperIcon } from "lucide-react"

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
  const { data, isError, refetch } = useArticles()

  if (data) {
    if (data.articles.length === 0) return <NoArticlesYet />
    return (
      <ul className="flex flex-col gap-4">
        {data.articles.map((article) => (
          <li key={article.id}>
            <ArticleCard article={article} />
          </li>
        ))}
      </ul>
    )
  }
  if (isError) return <LoadingFailed onRetry={() => refetch()} />
  return <LoadingArticles />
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

function LoadingFailed({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex flex-col items-start gap-4">
      <Alert variant="destructive">
        <CircleAlertIcon />
        <AlertTitle>Articles couldn't be loaded</AlertTitle>
        <AlertDescription>
          Check that the app is still running, then try again.
        </AlertDescription>
      </Alert>
      <Button variant="outline" onClick={onRetry}>
        Try again
      </Button>
    </div>
  )
}
