"use client"

import { ErrorState } from "@/components/error-state"

/** A crash inside one page stays inside it: the navigation keeps working. */
export default function PageError({
  error,
  reset,
}: {
  error: Error
  reset: () => void
}) {
  return (
    <ErrorState error={error} title="This page hit a problem" onRetry={reset} />
  )
}
