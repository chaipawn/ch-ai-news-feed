import { XIcon } from "lucide-react"
import { useState, type Ref, type SubmitEvent } from "react"

import { useSources, type SourceRef } from "@/articles/useArticles"
import type { FeedFilters as Filters } from "@/articles/useFeedAddress"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

const ALL_SOURCES = "all"
const LONGEST_SEARCH = 500

type FeedFiltersProps = {
  ref: Ref<HTMLElement>
  filters: Filters
  onChange: (filters: Filters) => void
  onRemove: (filters: Filters) => void
}

export function FeedFilters({
  ref,
  filters,
  onChange,
  onRemove,
}: FeedFiltersProps) {
  const { data: sources = [] } = useSources()

  return (
    <section
      ref={ref}
      tabIndex={-1}
      aria-label="Filters"
      className="flex flex-col gap-3 outline-none"
    >
      <div className="flex flex-wrap gap-2">
        <SearchForm
          text={filters.q ?? ""}
          onSearch={(text) => onChange({ ...filters, q: text || null })}
        />
        <SourceSelect
          sources={sources}
          selected={filters.source}
          onSelect={(source) => onChange({ ...filters, source })}
        />
      </div>
      <ActiveFilters filters={filters} sources={sources} onRemove={onRemove} />
    </section>
  )
}

type SearchFormProps = { text: string; onSearch: (text: string) => void }

function SearchForm({ text, onSearch }: SearchFormProps) {
  const [typed, setTyped] = useState(text)
  const [searched, setSearched] = useState(text)
  if (searched !== text) {
    setSearched(text)
    setTyped(text)
  }

  function search(event: SubmitEvent) {
    event.preventDefault()
    onSearch(typed.trim())
  }

  return (
    <form
      role="search"
      onSubmit={search}
      className="flex min-w-60 flex-1 gap-2"
    >
      <Input
        type="search"
        aria-label="Search articles"
        placeholder="Search articles"
        maxLength={LONGEST_SEARCH}
        value={typed}
        onValueChange={setTyped}
      />
      <Button type="submit" variant="outline">
        Search
      </Button>
    </form>
  )
}

type SourceSelectProps = {
  sources: SourceRef[]
  selected: number | null
  onSelect: (source: number | null) => void
}

function SourceSelect({ sources, selected, onSelect }: SourceSelectProps) {
  const items = [
    { value: ALL_SOURCES, label: "All sources" },
    ...sources.map(({ id, name }) => ({ value: String(id), label: name })),
  ]

  return (
    <Select
      items={items}
      value={selected === null ? ALL_SOURCES : String(selected)}
      onValueChange={(value: string | null) =>
        onSelect(value === null || value === ALL_SOURCES ? null : Number(value))
      }
    >
      <SelectTrigger aria-label="Source" className="max-w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent className="w-auto max-w-[calc(100vw-2rem)] min-w-(--anchor-width)">
        <SelectGroup>
          {items.map(({ value, label }) => (
            <SelectItem key={value} value={value}>
              {label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}

type ActiveFiltersProps = {
  filters: Filters
  sources: SourceRef[]
  onRemove: (filters: Filters) => void
}

function ActiveFilters({ filters, sources, onRemove }: ActiveFiltersProps) {
  const { source, tag, q } = filters
  const sourceName = sources.find(({ id }) => id === source)?.name ?? source
  const active = [
    source !== null && {
      label: `Source: ${sourceName}`,
      without: { ...filters, source: null },
    },
    tag !== null && {
      label: `Tag: ${tag}`,
      without: { ...filters, tag: null },
    },
    q !== null && { label: `Search: ${q}`, without: { ...filters, q: null } },
  ].filter((filter) => filter !== false)

  if (active.length === 0) return null
  return (
    <ul aria-label="Active filters" className="flex flex-wrap gap-1.5">
      {active.map(({ label, without }) => (
        <li key={label} className="flex max-w-full">
          <Button
            variant="secondary"
            size="xs"
            aria-label={`Remove filter ${label}`}
            className="max-w-full shrink"
            onClick={() => onRemove(without)}
          >
            <span className="truncate leading-5">{label}</span>
            <XIcon data-icon="inline-end" />
          </Button>
        </li>
      ))}
    </ul>
  )
}
