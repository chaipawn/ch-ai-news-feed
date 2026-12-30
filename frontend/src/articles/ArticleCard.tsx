import { useState } from "react"

import { ArticleDetails } from "@/articles/ArticleDetails"
import { ArticleTime } from "@/articles/ArticleTime"
import type { Article } from "@/articles/useArticles"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

type ArticleCardProps = {
  article: Article
  onSelectTag: (tag: string) => void
  onSelectSource: (source: number) => void
}

export function ArticleCard({
  article,
  onSelectTag,
  onSelectSource,
}: ArticleCardProps) {
  const hasTags = article.tags.length > 0
  const hasDetails = Object.keys(article.custom).length > 0

  return (
    <article>
      <Card>
        {article.image_url && <ArticleImage url={article.image_url} />}
        <CardHeader>
          <CardTitle>
            <h2 className="wrap-anywhere">
              <a
                href={article.url}
                target="_blank"
                rel="noreferrer"
                className="outline-offset-2 outline-foreground hover:underline focus-visible:outline-2"
              >
                {article.title}
              </a>
            </h2>
          </CardTitle>
          <CardDescription className="flex flex-wrap items-center gap-x-3">
            <Button
              variant="link"
              size="xs"
              className="max-w-full shrink px-0"
              onClick={() => onSelectSource(article.source.id)}
            >
              <span className="truncate leading-5">{article.source.name}</span>
            </Button>
            <ArticleTime
              published_at={article.published_at}
              first_seen_at={article.first_seen_at}
            />
          </CardDescription>
        </CardHeader>
        {(article.excerpt || hasTags || hasDetails) && (
          <CardContent className="flex flex-col gap-3">
            {article.excerpt && (
              <p className="wrap-anywhere">{article.excerpt}</p>
            )}
            {hasTags && <TagList tags={article.tags} onSelect={onSelectTag} />}
            {hasDetails && (
              <ArticleDetails title={article.title} custom={article.custom} />
            )}
          </CardContent>
        )}
      </Card>
    </article>
  )
}

function ArticleImage({ url }: { url: string }) {
  const [isBroken, setIsBroken] = useState(false)

  if (isBroken) return null
  return (
    <img
      referrerPolicy="no-referrer"
      src={url}
      alt=""
      loading="lazy"
      onError={() => setIsBroken(true)}
      className="h-48 w-full object-cover sm:h-64"
    />
  )
}

type TagListProps = { tags: string[]; onSelect: (tag: string) => void }

function TagList({ tags, onSelect }: TagListProps) {
  return (
    <ul aria-label="Tags" className="flex flex-wrap gap-1.5">
      {[...new Set(tags)].map((tag) => (
        <li key={tag} className="flex max-w-full">
          <Button
            variant="secondary"
            size="xs"
            className="max-w-full shrink"
            onClick={() => onSelect(tag)}
          >
            <span className="truncate leading-5">{tag}</span>
          </Button>
        </li>
      ))}
    </ul>
  )
}
