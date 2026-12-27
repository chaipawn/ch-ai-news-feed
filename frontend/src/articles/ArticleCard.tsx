import { ArticleTime } from "@/articles/ArticleTime"
import type { Article } from "@/articles/useArticles"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

type ArticleCardProps = { article: Article }

export function ArticleCard({ article }: ArticleCardProps) {
  return (
    <article>
      <Card>
        {article.image_url && (
          <img
            src={article.image_url}
            alt=""
            loading="lazy"
            className="h-48 w-full object-cover sm:h-64"
          />
        )}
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
          <CardDescription className="flex flex-wrap gap-x-3 wrap-anywhere">
            <span>{article.source.name}</span>
            <ArticleTime
              published_at={article.published_at}
              first_seen_at={article.first_seen_at}
            />
          </CardDescription>
        </CardHeader>
        {(article.excerpt || article.tags.length > 0) && (
          <CardContent className="flex flex-col gap-3">
            {article.excerpt && (
              <p className="wrap-anywhere">{article.excerpt}</p>
            )}
            {article.tags.length > 0 && <TagList tags={article.tags} />}
          </CardContent>
        )}
      </Card>
    </article>
  )
}

function TagList({ tags }: { tags: string[] }) {
  return (
    <ul aria-label="Tags" className="flex flex-wrap gap-1.5">
      {[...new Set(tags)].map((tag) => (
        <li key={tag} className="flex max-w-full">
          <Badge variant="secondary" className="max-w-full shrink">
            <span className="truncate leading-5">{tag}</span>
          </Badge>
        </li>
      ))}
    </ul>
  )
}
