import { fireEvent, render, screen, within } from "@testing-library/react"
import { userEvent } from "@testing-library/user-event"
import { afterEach, beforeEach, expect, test, vi } from "vitest"

import type { components } from "@/app/api-types"
import { App } from "@/app/App"
import {
  ARTICLE,
  articlesRequest,
  pageBefore,
  pageOf,
  serverError,
  sourcesOf,
  sourcesRequest,
  setUpFakeNetwork,
} from "@/articles/fake-network"

type Article = components["schemas"]["Article"]

setUpFakeNetwork()

beforeEach(() => {
  vi.stubEnv("TZ", "America/New_York")
})

afterEach(() => {
  vi.unstubAllEnvs()
})

function shownTitles() {
  return screen
    .getAllByRole("heading", { level: 2 })
    .map((title) => title.textContent)
}

async function openFeedWith(...articles: Article[]) {
  articlesRequest.mockResolvedValue(pageOf(...articles))
  render(<App />)
  return screen.findAllByRole("article")
}

test("lists the newest articles in the order the API returns them", async () => {
  await openFeedWith(
    { ...ARTICLE, id: 2, title: "ธนาคารกลางเลื่อนประกาศดอกเบี้ย" },
    { ...ARTICLE, id: 1, title: "A small startup opens" }
  )

  const titles = screen.getAllByRole("heading", { level: 2 })
  expect(titles.map((title) => title.textContent)).toEqual([
    "ธนาคารกลางเลื่อนประกาศดอกเบี้ย",
    "A small startup opens",
  ])
  expect(articlesRequest.mock.calls[0][0]).toBe("/api/articles")
})

test("opens the original site in a new tab from the title", async () => {
  await openFeedWith({ ...ARTICLE, title: "Rates held" })

  const link = screen.getByRole("link", { name: "Rates held" })
  expect(link.getAttribute("href")).toBe("https://www.news.example/a/1")
  expect(link.getAttribute("target")).toBe("_blank")
})

test("shows an article's excerpt, source and tags", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    excerpt: "The bank kept its rate.",
    source: { id: 2, name: "ข่าวเช้า" },
    tags: ["เศรษฐกิจ", "Banks"],
  })

  expect(within(card).getByText("The bank kept its rate.")).toBeDefined()
  expect(within(card).getByText("ข่าวเช้า")).toBeDefined()
  const tags = within(card).getByRole("list", { name: "Tags" })
  expect(
    within(tags)
      .getAllByRole("listitem")
      .map((tag) => tag.textContent)
  ).toEqual(["เศรษฐกิจ", "Banks"])
})

test("shows an article's image", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    image_url: "https://www.news.example/a/1.jpg",
  })

  expect(card.querySelector("img")?.src).toBe(
    "https://www.news.example/a/1.jpg"
  )
})

test("leaves out the image, excerpt and tags an article doesn't have", async () => {
  const [card] = await openFeedWith(ARTICLE)

  expect(card.querySelector("img")).toBeNull()
  expect(card.querySelector("p")).toBeNull()
  expect(within(card).queryByRole("list")).toBeNull()
})

test("shows the published time in the browser's time zone", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    published_at: { at: "2026-12-26T02:05:00Z", is_date_only: false },
  })

  expect(within(card).getByText("25 Dec 2026, 21:05")).toBeDefined()
})

test("shows the published date and no time when only the date is known", async () => {
  const startOf26DecemberInBangkok = "2026-12-25T17:00:00Z"
  const [card] = await openFeedWith({
    ...ARTICLE,
    published_at: { at: startOf26DecemberInBangkok, is_date_only: true },
  })

  expect(within(card).getByText("26 Dec 2026")).toBeDefined()
})

test("shows when an article was found if it has no published time", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    first_seen_at: "2026-12-26T12:00:00Z",
  })

  expect(within(card).getByText("Found 26 Dec 2026, 07:00")).toBeDefined()
})

test("shows HTML in text from sites as plain text", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    title: "<b>Bold</b> claim",
    excerpt: '<img src="x" onerror="alert(1)">',
    source: { id: 1, name: "<i>News</i>" },
    tags: ["<u>Tag</u>"],
  })

  for (const text of [
    "<b>Bold</b> claim",
    '<img src="x" onerror="alert(1)">',
    "<i>News</i>",
    "<u>Tag</u>",
  ]) {
    expect(within(card).getByText(text)).toBeDefined()
  }
  expect(card.querySelector("b, img, i, u")).toBeNull()
})

test("says that articles are loading", async () => {
  articlesRequest.mockReturnValue(new Promise(() => {}))
  render(<App />)

  expect(screen.getByRole("status").textContent).toBe("Loading articles…")
})

test("says when there are no articles yet", async () => {
  articlesRequest.mockResolvedValue(pageOf())
  render(<App />)

  expect(await screen.findByText("No articles yet")).toBeDefined()
  expect(screen.queryByRole("status")).toBeNull()
})

test.each([
  ["the server answers with an error", async () => serverError()],
  [
    "the server can't be reached",
    async () => Promise.reject(new TypeError("Failed to fetch")),
  ],
])("says when articles can't be loaded because %s", async (_, answer) => {
  articlesRequest.mockImplementation(answer)
  render(<App />)

  const alert = await screen.findByRole("alert")
  expect(within(alert).getByText("Articles couldn't be loaded")).toBeDefined()
  expect(screen.queryByText("No articles yet")).toBeNull()
})

test("loads the articles when retrying after an error", async () => {
  articlesRequest.mockResolvedValueOnce(serverError())
  articlesRequest.mockResolvedValueOnce(
    pageOf({ ...ARTICLE, title: "Back again" })
  )
  render(<App />)

  await userEvent.click(
    await screen.findByRole("button", { name: "Try again" })
  )

  expect(await screen.findByRole("link", { name: "Back again" })).toBeDefined()
  expect(screen.queryByRole("alert")).toBeNull()
})

test("loads articles while the computer is offline", async () => {
  window.dispatchEvent(new Event("offline"))
  try {
    const cards = await openFeedWith(ARTICLE)
    expect(cards).toHaveLength(1)
  } finally {
    window.dispatchEvent(new Event("online"))
  }
})

test("adds the next page below the articles already shown", async () => {
  articlesRequest.mockResolvedValueOnce(
    pageBefore("older+1", { ...ARTICLE, id: 3, title: "Newest" })
  )
  articlesRequest.mockResolvedValueOnce(
    pageOf(
      { ...ARTICLE, id: 2, title: "Older" },
      { ...ARTICLE, id: 1, title: "Oldest" }
    )
  )
  render(<App />)

  await userEvent.click(
    await screen.findByRole("button", { name: "Load more" })
  )

  await screen.findByRole("link", { name: "Oldest" })
  expect(shownTitles()).toEqual(["Newest", "Older", "Oldest"])
  expect(articlesRequest.mock.calls[1][0]).toBe(
    "/api/articles?cursor=older%2B1"
  )
})

test("offers no more articles after the last page", async () => {
  articlesRequest.mockResolvedValueOnce(
    pageBefore("older", { ...ARTICLE, id: 2 })
  )
  articlesRequest.mockResolvedValueOnce(
    pageOf({ ...ARTICLE, id: 1, title: "The last one" })
  )
  render(<App />)

  await userEvent.click(
    await screen.findByRole("button", { name: "Load more" })
  )

  await screen.findByRole("link", { name: "The last one" })
  expect(screen.queryByRole("button", { name: "Load more" })).toBeNull()
})

test("moves keyboard focus to the first article added", async () => {
  articlesRequest.mockResolvedValueOnce(
    pageBefore("older", { ...ARTICLE, id: 3 })
  )
  articlesRequest.mockResolvedValueOnce(
    pageBefore(
      "oldest",
      { ...ARTICLE, id: 2, title: "First added" },
      { ...ARTICLE, id: 1, title: "Second added" }
    )
  )
  render(<App />)
  const loadMore = await screen.findByRole("button", { name: "Load more" })

  loadMore.focus()
  await userEvent.keyboard("{Enter}")

  const firstAdded = await screen.findByRole("link", { name: "First added" })
  await vi.waitFor(() => expect(document.activeElement).toBe(firstAdded))
})

test("keeps the articles shown when loading more fails, and retries", async () => {
  articlesRequest.mockResolvedValueOnce(
    pageBefore("older", { ...ARTICLE, id: 2, title: "Newest" })
  )
  articlesRequest.mockResolvedValueOnce(serverError())
  articlesRequest.mockResolvedValueOnce(
    pageOf({ ...ARTICLE, id: 1, title: "Older" })
  )
  render(<App />)

  await userEvent.click(
    await screen.findByRole("button", { name: "Load more" })
  )
  const alert = await screen.findByRole("alert")
  expect(
    within(alert).getByText("More articles couldn't be loaded")
  ).toBeDefined()
  expect(shownTitles()).toEqual(["Newest"])
  const retry = screen.getByRole("button", { name: "Try again" })
  expect(document.activeElement).toBe(retry)

  await userEvent.click(retry)
  await screen.findByRole("link", { name: "Older" })
  expect(shownTitles()).toEqual(["Newest", "Older"])
  expect(screen.queryByRole("alert")).toBeNull()
})

test("shows custom fields once their details are opened", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    title: "Rates held",
    custom: { Place: ["Bangkok", "เชียงใหม่"], Price: ["<b>20</b>"] },
  })
  expect(within(card).queryByText("Bangkok")).toBeNull()

  within(card).getByRole("button", { name: "Details of Rates held" }).focus()
  await userEvent.keyboard("{Enter}")

  expect(
    within(card)
      .getAllByRole("term")
      .map((name) => name.textContent)
  ).toEqual(["Place", "Price"])
  expect(
    within(card)
      .getAllByRole("definition")
      .map((value) => value.textContent)
  ).toEqual(["Bangkok", "เชียงใหม่", "<b>20</b>"])
})

test("has no details when an article has no custom fields", async () => {
  const [card] = await openFeedWith({ ...ARTICLE, custom: {} })

  expect(within(card).queryByRole("button", { name: /^Details/ })).toBeNull()
})

test("loads images without sending a referrer", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    image_url: "https://www.news.example/a/1.jpg",
  })

  expect(card.querySelector("img")?.getAttribute("referrerpolicy")).toBe(
    "no-referrer"
  )
})

test("hides an image that can't be loaded", async () => {
  const [card] = await openFeedWith({
    ...ARTICLE,
    image_url: "https://www.news.example/missing.jpg",
  })

  fireEvent.error(card.querySelector("img")!)

  expect(card.querySelector("img")).toBeNull()
})

test("loads the source names too when retrying after an error", async () => {
  sourcesRequest.mockResolvedValueOnce(serverError())
  sourcesRequest.mockResolvedValueOnce(sourcesOf({ id: 7, name: "Tech Daily" }))
  articlesRequest.mockResolvedValueOnce(serverError())
  articlesRequest.mockResolvedValueOnce(pageOf(ARTICLE))
  render(<App />)

  await userEvent.click(
    await screen.findByRole("button", { name: "Try again" })
  )
  await userEvent.click(await screen.findByRole("combobox", { name: "Source" }))

  expect(
    await screen.findByRole("option", { name: "Tech Daily" })
  ).toBeDefined()
})
