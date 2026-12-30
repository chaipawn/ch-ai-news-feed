import type { Article } from "@/articles/useArticles"

const PAGE_LOCALE = "en-GB"
const TIME_ZONE_OF_DATE_ONLY_ARTICLES = "Asia/Bangkok"

type ArticleTimeProps = Pick<Article, "published_at" | "first_seen_at">

export function ArticleTime({ published_at, first_seen_at }: ArticleTimeProps) {
  if (!published_at) {
    return (
      <time dateTime={first_seen_at}>Found {dayAndTime(first_seen_at)}</time>
    )
  }
  if (published_at.is_date_only) {
    return <time dateTime={published_at.at}>{day(published_at.at)}</time>
  }
  return <time dateTime={published_at.at}>{dayAndTime(published_at.at)}</time>
}

function dayAndTime(at: string) {
  return new Date(at).toLocaleString(PAGE_LOCALE, {
    dateStyle: "medium",
    timeStyle: "short",
  })
}

function day(at: string) {
  return new Date(at).toLocaleDateString(PAGE_LOCALE, {
    dateStyle: "medium",
    timeZone: TIME_ZONE_OF_DATE_ONLY_ARTICLES,
  })
}
