import { render, screen } from "@testing-library/react"
import { expect, test, vi } from "vitest"

import { App } from "./App"

test("shows the app's name as the page heading", () => {
  vi.stubGlobal("fetch", () => new Promise(() => {}))
  render(<App />)

  expect(
    screen.getByRole("heading", { level: 1, name: "News feed" })
  ).toBeDefined()
})
