import Link from "next/link"

import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
} from "@/components/ui/empty"

export default function NotFound() {
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <Empty className="max-w-md border bg-card">
        <EmptyHeader>
          <p className="numeric text-sm text-muted-foreground">404</p>
          {/* A real heading: this is the page's title, not just an empty-state label. */}
          <h1 className="text-lg font-medium tracking-tight">Page not found</h1>
          <EmptyDescription>
            The link may be old, or the page was moved.
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button asChild>
            <Link href="/dashboard">Go to the dashboard</Link>
          </Button>
        </EmptyContent>
      </Empty>
    </main>
  )
}
