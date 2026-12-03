import { ArrowUpRight, Check, RotateCcw } from "lucide-react"
import Link from "next/link"

import { ScoreBadge } from "@/components/score-badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import type { Schemas } from "@/lib/api/client"

export function SummaryCard({
  summary,
}: {
  summary: Schemas["InterviewSummary"]
}) {
  return (
    <Card className="border-primary/30">
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle>Interview summary</CardTitle>
        <div className="flex items-center gap-2">
          <span className="text-sm text-muted-foreground">Overall</span>
          <ScoreBadge score={summary.overall_score} size="lg" />
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <p className="text-sm text-pretty break-words">{summary.summary}</p>
        <div className="grid gap-5 sm:grid-cols-2">
          <SummaryList
            title="Your strengths"
            items={summary.top_strengths}
            icon="check"
          />
          <SummaryList
            title="Focus on next"
            items={summary.focus_areas}
            icon="arrow"
          />
        </div>
        <Button asChild variant="outline">
          <Link href="/interviews/new">
            <RotateCcw aria-hidden /> Practise again
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}

function SummaryList({
  title,
  items,
  icon,
}: {
  title: string
  items: string[]
  icon: "check" | "arrow"
}) {
  const Icon = icon === "check" ? Check : ArrowUpRight
  return (
    <div className="min-w-0">
      <h3 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
        {title}
      </h3>
      <ul className="mt-2 space-y-1.5">
        {items.map((item) => (
          <li key={item} className="flex gap-2 text-sm break-words">
            <Icon
              className={
                icon === "check"
                  ? "mt-0.5 size-4 shrink-0 text-success"
                  : "mt-0.5 size-4 shrink-0 text-primary"
              }
              aria-hidden
            />
            <span className="min-w-0">{item}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
