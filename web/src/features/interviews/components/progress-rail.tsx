import { cn } from "@/lib/utils"

import type { Interview } from "../api"

/**
 * Where the interview is: one row per question, with its score once answered.
 * Desktop: a list beside the conversation. Phone: a slim bar of segments.
 */
export function ProgressRail({ interview }: { interview: Interview }) {
  const byNumber = new Map(interview.turns.map((turn) => [turn.number, turn]))
  const steps = Array.from(
    { length: interview.question_count },
    (_, i) => i + 1,
  )
  return (
    <ol className="space-y-1">
      {steps.map((number) => {
        const turn = byNumber.get(number)
        const current = !turn?.evaluation && number === nextNumber(interview)
        return (
          <li key={number}>
            <a
              href={turn ? `#question-${number}` : undefined}
              aria-current={current ? "step" : undefined}
              className={cn(
                "flex h-9 items-center justify-between rounded-md px-2.5 text-sm",
                current && "bg-accent font-medium text-accent-foreground",
                !current && turn && "hover:bg-muted",
                !turn && !current && "text-muted-foreground",
              )}
            >
              <span>Question {number}</span>
              <span className="numeric text-xs">
                {turn?.evaluation
                  ? `${turn.evaluation.score}/5`
                  : current
                    ? "now"
                    : "–"}
              </span>
            </a>
          </li>
        )
      })}
    </ol>
  )
}

export function ProgressBar({ interview }: { interview: Interview }) {
  const done = interview.turns.filter((turn) => turn.evaluation).length
  return (
    <div
      className="flex gap-1"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={interview.question_count}
      aria-valuenow={done}
      aria-label="Questions answered"
    >
      {Array.from({ length: interview.question_count }, (_, i) => (
        <span
          key={i}
          className={cn(
            "h-1.5 flex-1 rounded-full",
            i < done ? "bg-primary" : "bg-muted",
          )}
        />
      ))}
    </div>
  )
}

/** The question being asked or about to be asked (1-based); past the end once all are answered. */
function nextNumber(interview: Interview): number {
  return interview.status === "awaiting_answer"
    ? interview.current_number
    : interview.current_number + 1
}
