import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { useState } from "react"

import { FeedPage } from "@/articles/FeedPage"

export function App() {
  const [queryClient] = useState(createLocalQueryClient)

  return (
    <QueryClientProvider client={queryClient}>
      <div className="mx-auto flex min-h-svh max-w-3xl flex-col gap-6 p-4">
        <header>
          <h1 className="text-2xl font-semibold">News feed</h1>
        </header>
        <main className="flex flex-1 flex-col gap-4">
          <FeedPage />
        </main>
      </div>
    </QueryClientProvider>
  )
}

function createLocalQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { networkMode: "always", retry: false } },
  })
}
