import { render, screen, waitFor, within } from "@testing-library/react"
import { userEvent } from "@testing-library/user-event"
import { beforeEach, expect, test } from "vitest"

import { App } from "@/app/App"
import {
  ARTICLE,
  articlesRequest,
  pageOf,
  sourcesOf,
  sourcesRequest,
  setUpFakeNetwork,
} from "@/articles/fake-network"

const RATES = {
  ...ARTICLE,
  id: 1,
  title: "Rates held",
  source: { id: 1, name: "Morning News" },
  tags: ["ดอกเบี้ย"],
}
const ROBOTS = {
  ...ARTICLE,
  id: 2,
  title: "Robots arrive",
  source: { id: 2, name: "Tech Daily" },
  tags: ["AI & robots"],
}

setUpFakeNetwork()

beforeEach(() => {
  sourcesRequest.mockImplementation(async () =>
    sourcesOf(RATES.source, ROBOTS.source)
  )
  articlesRequest.mockImplementation(async (url) => {
    switch (decodeURIComponent(url).replaceAll("+", " ")) {
      case "/api/articles":
        return pageOf(ROBOTS, RATES)
      case "/api/articles?source=1":
      case "/api/articles?tag=ดอกเบี้ย":
      case "/api/articles?q=rates held":
      case "/api/articles?source=1&tag=ดอกเบี้ย&q=rates":
        return pageOf(RATES)
      case "/api/articles?tag=AI & robots":
        return pageOf(ROBOTS)
      default:
        return pageOf()
    }
  })
})

function openFeedAt(address: string) {
  window.history.pushState(null, "", address)
  render(<App />)
}

function address() {
  return decodeURIComponent(
    window.location.pathname + window.location.search
  ).replaceAll("+", " ")
}

async function waitForTitles(...titles: string[]) {
  await waitFor(() =>
    expect(
      screen
        .queryAllByRole("heading", { level: 2 })
        .map((title) => title.textContent)
    ).toEqual(titles)
  )
}

test("filters by a tag clicked on an article", async () => {
  openFeedAt("/")

  await userEvent.click(
    await screen.findByRole("button", { name: "AI & robots" })
  )

  await waitForTitles("Robots arrive")
  expect(address()).toBe("/?tag=AI & robots")
})

test("filters by a source clicked on an article", async () => {
  openFeedAt("/")

  await userEvent.click(
    await screen.findByRole("button", { name: "Morning News" })
  )

  await waitForTitles("Rates held")
  expect(address()).toBe("/?source=1")
})

test("moves focus to the filters after filtering from an article", async () => {
  openFeedAt("/")

  await userEvent.click(
    await screen.findByRole("button", { name: "Morning News" })
  )

  expect(document.activeElement).toBe(
    screen.getByRole("region", { name: "Filters" })
  )
})

test("filters by a source chosen from the list, and goes back to all", async () => {
  openFeedAt("/")
  await waitForTitles("Robots arrive", "Rates held")

  await userEvent.click(screen.getByRole("combobox", { name: "Source" }))
  await userEvent.click(
    await screen.findByRole("option", { name: "Morning News" })
  )
  await waitForTitles("Rates held")
  expect(address()).toBe("/?source=1")

  await userEvent.click(screen.getByRole("combobox", { name: "Source" }))
  await userEvent.click(
    await screen.findByRole("option", { name: "All sources" })
  )
  await waitForTitles("Robots arrive", "Rates held")
  expect(address()).toBe("/")
})

test("searches for the typed text on Enter", async () => {
  openFeedAt("/")

  await userEvent.type(
    screen.getByRole("searchbox", { name: "Search articles" }),
    " rates held {Enter}"
  )

  await waitForTitles("Rates held")
  expect(address()).toBe("/?q=rates held")
})

test("adds one history entry for a search, not one for every letter", async () => {
  openFeedAt("/")
  const entriesBefore = window.history.length

  await userEvent.type(
    screen.getByRole("searchbox", { name: "Search articles" }),
    "rates held"
  )
  expect(address()).toBe("/")
  await userEvent.keyboard("{Enter}")

  expect(address()).toBe("/?q=rates held")
  expect(window.history.length).toBe(entriesBefore + 1)
})

test("opens an address with its filters and search", async () => {
  openFeedAt("/?source=1&tag=ดอกเบี้ย&q=rates")

  await waitForTitles("Rates held")
  expect(
    screen.getByRole<HTMLInputElement>("searchbox", { name: "Search articles" })
      .value
  ).toBe("rates")
  await waitFor(() =>
    expect(
      screen.getByRole("combobox", { name: "Source" }).textContent
    ).toContain("Morning News")
  )
  expect(
    screen.getByRole("button", { name: "Remove filter Tag: ดอกเบี้ย" })
  ).toBeDefined()
})

test("goes back to the filters and search used before", async () => {
  openFeedAt("/?q=rates held")
  await waitForTitles("Rates held")
  const search = screen.getByRole<HTMLInputElement>("searchbox", {
    name: "Search articles",
  })
  await userEvent.clear(search)
  await userEvent.type(search, "nothing like it{Enter}")
  await waitForTitles()

  window.history.back()

  await waitForTitles("Rates held")
  expect(search.value).toBe("rates held")
})

test("removes one filter and keeps the others", async () => {
  openFeedAt("/?source=1&tag=ดอกเบี้ย")

  await userEvent.click(
    await screen.findByRole("button", { name: "Remove filter Tag: ดอกเบี้ย" })
  )

  await waitForTitles("Rates held")
  expect(address()).toBe("/?source=1")
  expect(document.activeElement).toBe(
    screen.getByRole("region", { name: "Filters" })
  )
})

test("shows no filters to remove when none are active", async () => {
  openFeedAt("/")
  await waitForTitles("Robots arrive", "Rates held")

  expect(screen.queryByRole("button", { name: /^Remove filter/ })).toBeNull()
})

test("says when nothing matches, and clears every filter from there", async () => {
  openFeedAt("/?source=2&q=nothing")

  const message = await screen.findByText("No matching articles")
  expect(message).toBeDefined()
  expect(screen.queryByText("No articles yet")).toBeNull()

  await userEvent.click(screen.getByRole("button", { name: "Clear filters" }))
  await waitForTitles("Robots arrive", "Rates held")
  expect(address()).toBe("/")
})

test("shows a tag containing HTML as plain text in the active filters", async () => {
  openFeedAt("/?tag=<b>x</b>")

  const filters = await screen.findByRole("region", { name: "Filters" })
  expect(within(filters).getByText("Tag: <b>x</b>")).toBeDefined()
  expect(filters.querySelector("b")).toBeNull()
})
