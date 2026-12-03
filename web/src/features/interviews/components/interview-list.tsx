"use client"

import { MessagesSquare, Plus } from "lucide-react"
import Link from "next/link"

import { ErrorState } from "@/components/error-state"
import { ScoreBadge } from "@/components/score-badge"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatDateTime } from "@/lib/format"

import {
  FOCUS_LABELS,
  STATUS_LABELS,
  useInterviews,
  type InterviewListItem,
} from "../api"

export function InterviewList({ limit }: { limit?: number }) {
  const query = useInterviews()

  if (query.isPending) return <ListSkeleton />
  if (query.isError)
    return <ErrorState error={query.error} onRetry={() => query.refetch()} />

  const items = query.data.pages.flatMap((page) => page.items).slice(0, limit)
  if (items.length === 0) return <NoInterviews />

  return (
    <div className="space-y-3">
      {/* Phone: stacked rows. */}
      <ul className="space-y-2 md:hidden">
        {items.map((item) => (
          <li key={item.id}>
            <Link
              href={`/interviews/${item.id}`}
              className="block rounded-lg border bg-card p-4 transition-colors hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              <div className="flex items-center justify-between gap-3">
                <StatusBadge item={item} />
                <ScoreBadge score={item.overall_score} />
              </div>
              <p className="mt-2 text-sm font-medium">
                {FOCUS_LABELS[item.focus]} interview
              </p>
              <p className="numeric mt-1 text-xs text-muted-foreground">
                {formatDateTime(item.created_at)} · {progressText(item)}
              </p>
            </Link>
          </li>
        ))}
      </ul>

      {/* Desktop: a table. */}
      <Card className="hidden py-0 md:block">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Started</TableHead>
              <TableHead>Focus</TableHead>
              <TableHead>Progress</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="pr-4 text-right">Score</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((item) => (
              <TableRow key={item.id} className="relative">
                <TableCell className="numeric pl-4 text-muted-foreground">
                  {/* The whole row is the link (the ::after covers it). */}
                  <Link
                    href={`/interviews/${item.id}`}
                    className="after:absolute after:inset-0 focus-visible:outline-none"
                  >
                    {formatDateTime(item.created_at)}
                  </Link>
                </TableCell>
                <TableCell>{FOCUS_LABELS[item.focus]}</TableCell>
                <TableCell className="numeric">{progressText(item)}</TableCell>
                <TableCell>
                  <StatusBadge item={item} />
                </TableCell>
                <TableCell className="pr-4 text-right">
                  <ScoreBadge score={item.overall_score} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>

      {!limit && query.hasNextPage ? (
        <div className="flex justify-center">
          <Button
            variant="outline"
            onClick={() => query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
          >
            {query.isFetchingNextPage ? "Loading…" : "Load more"}
          </Button>
        </div>
      ) : null}
    </div>
  )
}

function progressText(item: InterviewListItem): string {
  const answered =
    item.status === "awaiting_answer"
      ? item.current_number - 1
      : item.current_number
  return `${Math.max(answered, 0)} of ${item.question_count} answered`
}

function StatusBadge({ item }: { item: InterviewListItem }) {
  return (
    <Badge variant={item.status === "completed" ? "secondary" : "outline"}>
      {STATUS_LABELS[item.status]}
    </Badge>
  )
}

function NoInterviews() {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <MessagesSquare aria-hidden />
        </EmptyMedia>
        <EmptyTitle>No interviews yet</EmptyTitle>
        <EmptyDescription>
          Pick a resume and a job description, and the interviewer will ask
          questions about both, then score each answer.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button asChild>
          <Link href="/interviews/new">
            <Plus aria-hidden /> New interview
          </Link>
        </Button>
      </EmptyContent>
    </Empty>
  )
}

function ListSkeleton() {
  return (
    <div className="space-y-2" aria-busy="true" aria-label="Loading interviews">
      {Array.from({ length: 3 }, (_, i) => (
        <Skeleton key={i} className="h-14 w-full" />
      ))}
    </div>
  )
}
