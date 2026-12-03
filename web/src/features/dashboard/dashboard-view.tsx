"use client"

import { Check, Plus } from "lucide-react"
import Link from "next/link"

import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useProfile } from "@/features/account/api"
import { useDocuments } from "@/features/documents/api"
import { useInterviews } from "@/features/interviews/api"
import { InterviewList } from "@/features/interviews/components/interview-list"
import { formatRelative, formatScore } from "@/lib/format"
import { cn } from "@/lib/utils"

export function DashboardView() {
  const interviews = useInterviews()
  const documents = useDocuments()
  const profile = useProfile()

  const allInterviews =
    interviews.data?.pages.flatMap((page) => page.items) ?? []
  const allDocuments = documents.data?.pages.flatMap((page) => page.items) ?? []
  const completed = allInterviews.filter((item) => item.status === "completed")
  const scores = completed.flatMap((item) =>
    item.overall_score === null ? [] : [item.overall_score],
  )
  const average = scores.length
    ? scores.reduce((a, b) => a + b, 0) / scores.length
    : null
  const ready = allDocuments.filter((document) => document.status === "ready")
  const loading =
    interviews.isPending || documents.isPending || profile.isPending

  const steps = [
    {
      label: "Fill in your profile",
      done: Boolean(profile.data),
      href: "/settings",
    },
    {
      label: "Add your resume",
      done: ready.some((d) => d.kind === "resume"),
      href: "/documents",
    },
    {
      label: "Add a job description",
      done: ready.some((d) => d.kind === "job_description"),
      href: "/documents",
    },
    {
      label: "Run your first interview",
      done: allInterviews.length > 0,
      href: "/interviews/new",
    },
  ]
  const setupDone = steps.every((step) => step.done)

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="Interviews completed"
          value={String(completed.length)}
          loading={loading}
        />
        <StatTile
          label="Average score"
          value={average === null ? "–" : `${formatScore(average)}/5`}
          loading={loading}
        />
        <StatTile
          label="Documents ready"
          value={String(ready.length)}
          loading={loading}
        />
        <StatTile
          label="Last practice"
          value={
            allInterviews[0] ? formatRelative(allInterviews[0].created_at) : "–"
          }
          loading={loading}
        />
      </div>

      {!loading && !setupDone ? (
        <Card>
          <CardHeader>
            <CardTitle>Get ready in four steps</CardTitle>
            <CardDescription>
              Each one makes the interview more like the real thing.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="grid gap-2 sm:grid-cols-2">
              {steps.map((step, index) => (
                <li key={step.label}>
                  <Link
                    href={step.href}
                    className={cn(
                      "flex items-center gap-3 rounded-md border p-3 text-sm transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                      step.done && "text-muted-foreground",
                    )}
                  >
                    <span
                      className={cn(
                        "numeric grid size-6 shrink-0 place-items-center rounded-full border text-xs",
                        step.done &&
                          "border-success/30 bg-success/10 text-success",
                      )}
                    >
                      {step.done ? (
                        <Check className="size-3.5" aria-label="Done" />
                      ) : (
                        index + 1
                      )}
                    </span>
                    <span className={cn(step.done && "line-through")}>
                      {step.label}
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      ) : null}

      <section aria-labelledby="recent-heading" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="recent-heading" className="text-base font-semibold">
            Recent interviews
          </h2>
          <div className="flex gap-2">
            <Button asChild variant="outline" size="sm">
              <Link href="/interviews">View all</Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/interviews/new">
                <Plus aria-hidden /> New interview
              </Link>
            </Button>
          </div>
        </div>
        <InterviewList limit={5} />
      </section>
    </div>
  )
}

function StatTile({
  label,
  value,
  loading,
}: {
  label: string
  value: string
  loading: boolean
}) {
  return (
    <Card className="gap-1 py-4">
      <CardContent className="px-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        {loading ? (
          <Skeleton className="mt-2 h-7 w-16" />
        ) : (
          <p className="numeric mt-1 truncate text-2xl font-medium">{value}</p>
        )}
      </CardContent>
    </Card>
  )
}
