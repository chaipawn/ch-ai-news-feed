import { useRef } from "react"

import { ArticleList } from "@/articles/ArticleList"
import { FeedFilters } from "@/articles/FeedFilters"
import {
  NO_FILTERS,
  toSearchParams,
  useFeedAddress,
  type FeedFilters as Filters,
} from "@/articles/useFeedAddress"

export function FeedPage() {
  const { filters, openFeedWith } = useFeedAddress()
  const filterArea = useRef<HTMLElement>(null)

  function openFeedAndFocusFilters(changed: Filters) {
    openFeedWith(changed)
    filterArea.current?.focus()
  }

  return (
    <>
      <FeedFilters
        ref={filterArea}
        filters={filters}
        onChange={openFeedWith}
        onRemove={openFeedAndFocusFilters}
      />
      <ArticleList
        key={toSearchParams(filters).toString()}
        filters={filters}
        onSelectTag={(tag) => openFeedAndFocusFilters({ ...filters, tag })}
        onSelectSource={(source) =>
          openFeedAndFocusFilters({ ...filters, source })
        }
        onClearFilters={() => openFeedAndFocusFilters(NO_FILTERS)}
      />
    </>
  )
}
