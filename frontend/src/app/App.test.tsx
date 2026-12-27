import { render, screen } from "@testing-library/react"
import { expect, test } from "vitest"

import { articlesRequest, setUpFakeNetwork } from "@/articles/fake-network"

import { App } from "./App"

setUpFakeNetwork()

test("shows the app's name as the page heading", () => {
  articlesRequest.mockReturnValue(new Promise(() => {}))
  render(<App />)

  expect(
    screen.getByRole("heading", { level: 1, name: "News feed" })
  ).toBeDefined()
})
