import { ChevronDownIcon } from "lucide-react"

import type { Article } from "@/articles/useArticles"
import { Button } from "@/components/ui/button"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"

type ArticleDetailsProps = Pick<Article, "title" | "custom">

export function ArticleDetails({ title, custom }: ArticleDetailsProps) {
  return (
    <Collapsible className="flex flex-col items-start gap-2">
      <CollapsibleTrigger
        aria-label={`Details of ${title}`}
        render={<Button variant="outline" size="sm" />}
      >
        Details
        <ChevronDownIcon
          data-icon="inline-end"
          className="in-aria-expanded:rotate-180"
        />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <dl className="flex flex-col gap-2 wrap-anywhere">
          {Object.entries(custom).map(([name, values]) => (
            <div key={name}>
              <dt className="text-muted-foreground">{name}</dt>
              {[...new Set(values)].map((value) => (
                <dd key={value}>{value}</dd>
              ))}
            </div>
          ))}
        </dl>
      </CollapsibleContent>
    </Collapsible>
  )
}
