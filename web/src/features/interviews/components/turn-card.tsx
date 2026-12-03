import { Card, CardContent } from "@/components/ui/card"
import { formatDateTime } from "@/lib/format"

import type { Turn } from "../api"
import { EvaluationPanel } from "./evaluation-panel"

/** One answered question: the question, the answer, and its feedback. */
export function TurnCard({ turn, total }: { turn: Turn; total: number }) {
  return (
    <Card id={`question-${turn.number}`} className="scroll-mt-20">
      <CardContent className="space-y-4">
        <div className="flex items-baseline justify-between gap-3">
          <p className="numeric text-xs text-muted-foreground">
            Question {turn.number} of {total}
          </p>
          {turn.answered_at ? (
            <time
              dateTime={turn.answered_at}
              className="numeric text-xs text-muted-foreground"
            >
              {formatDateTime(turn.answered_at)}
            </time>
          ) : null}
        </div>
        <p className="font-medium text-pretty break-words">{turn.question}</p>
        {turn.answer ? (
          <section
            aria-label={`Answer to question ${turn.number}`}
            className="border-l-2 pl-3"
          >
            <p className="text-xs text-muted-foreground">Your answer</p>
            <p className="mt-1 text-sm break-words whitespace-pre-wrap">
              {turn.answer}
            </p>
          </section>
        ) : null}
        {turn.evaluation ? (
          <EvaluationPanel evaluation={turn.evaluation} />
        ) : null}
      </CardContent>
    </Card>
  )
}
