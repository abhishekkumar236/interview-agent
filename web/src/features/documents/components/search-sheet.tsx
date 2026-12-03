"use client"

import { Search } from "lucide-react"
import { useState, type FormEvent } from "react"

import { ErrorState } from "@/components/error-state"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"

import { useDocumentSearch, type DocumentItem } from "../api"

/**
 * Search one document by meaning (the same search the interviewer uses). Handy to check
 * what the interviewer "sees" in your resume.
 */
export function SearchSheet({
  document,
  onOpenChange,
}: {
  document: DocumentItem | null
  onOpenChange: (open: boolean) => void
}) {
  return (
    <Sheet open={document !== null} onOpenChange={onOpenChange}>
      <SheetContent className="flex w-full flex-col gap-0 sm:max-w-md">
        {document ? <SearchBody key={document.id} document={document} /> : null}
      </SheetContent>
    </Sheet>
  )
}

function SearchBody({ document }: { document: DocumentItem }) {
  const [input, setInput] = useState("")
  const [query, setQuery] = useState("")
  const search = useDocumentSearch(document.id, query)

  function submit(event: FormEvent) {
    event.preventDefault()
    setQuery(input.trim())
  }

  return (
    <>
      <SheetHeader className="border-b">
        <SheetTitle className="truncate pr-8">{document.title}</SheetTitle>
        <SheetDescription>
          Search by meaning, not just exact words.
        </SheetDescription>
      </SheetHeader>
      <form onSubmit={submit} className="flex gap-2 border-b p-4">
        <label htmlFor="search-query" className="sr-only">
          Search this document
        </label>
        <Input
          id="search-query"
          value={input}
          maxLength={500}
          onChange={(event) => setInput(event.target.value)}
          placeholder="e.g. team leadership"
          autoFocus
        />
        <Button
          type="submit"
          size="icon"
          aria-label="Run search"
          disabled={!input.trim()}
        >
          <Search aria-hidden />
        </Button>
      </form>
      <div className="flex-1 overflow-y-auto p-4">
        {!query ? (
          <p className="text-sm text-muted-foreground">
            Try a skill, a result or a requirement.
          </p>
        ) : search.isPending ? (
          <div className="space-y-3">
            <Skeleton className="h-20 w-full" />
            <Skeleton className="h-20 w-full" />
          </div>
        ) : search.isError ? (
          <ErrorState
            error={search.error}
            title="Search failed"
            onRetry={() => search.refetch()}
          />
        ) : search.data.results.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing found.</p>
        ) : (
          <ol className="space-y-3">
            {search.data.results.map((result) => (
              <li key={result.ordinal} className="rounded-lg border p-3">
                <div className="flex items-center justify-between gap-3">
                  <span className="numeric text-xs text-muted-foreground">
                    Passage {result.ordinal + 1}
                  </span>
                  <span className="numeric text-xs text-primary">
                    {Math.round(result.score * 100)}% match
                  </span>
                </div>
                <p className="mt-1.5 line-clamp-6 text-sm break-words whitespace-pre-wrap">
                  {result.text}
                </p>
              </li>
            ))}
          </ol>
        )}
      </div>
    </>
  )
}
