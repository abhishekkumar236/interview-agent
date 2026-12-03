import { ArrowUpRight, Check } from "lucide-react"

import { ScoreBadge } from "@/components/score-badge"

import type { Evaluation } from "../api"

export function EvaluationPanel({ evaluation }: { evaluation: Evaluation }) {
  return (
    <section
      aria-label="Feedback"
      className="space-y-4 rounded-lg border bg-muted/40 p-4"
    >
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-sm font-medium">Feedback</h4>
        <ScoreBadge score={evaluation.score} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <FeedbackList
          title="What worked"
          items={evaluation.strengths}
          tone="good"
        />
        <FeedbackList
          title="To improve"
          items={evaluation.improvements}
          tone="improve"
        />
      </div>
      <div>
        <h5 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
          A stronger answer
        </h5>
        <p className="mt-1 text-sm text-pretty break-words">
          {evaluation.stronger_answer}
        </p>
      </div>
    </section>
  )
}

function FeedbackList({
  title,
  items,
  tone,
}: {
  title: string
  items: string[]
  tone: "good" | "improve"
}) {
  const Icon = tone === "good" ? Check : ArrowUpRight
  return (
    <div className="min-w-0">
      <h5 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
        {title}
      </h5>
      <ul className="mt-1.5 space-y-1.5">
        {items.map((item) => (
          <li key={item} className="flex gap-2 text-sm break-words">
            <Icon
              className={
                tone === "good"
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
