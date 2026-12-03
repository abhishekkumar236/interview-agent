import { LoaderCircle } from "lucide-react"

import type { Stage } from "../use-interview-session"

const TOOL_MESSAGES: Record<string, string> = {
  search_resume: "Looking through your resume…",
  search_job_description: "Checking the job description…",
}

const STAGE_MESSAGES: Record<Stage, string> = {
  planning: "Planning your interview from your resume and the job description…",
  searching: "Looking things up…",
  transcribing: "Transcribing your answer…",
  evaluating: "Evaluating your answer…",
  summarising: "Writing your summary…",
}

/** What the interviewer is doing right now, for the moments before text appears. */
export function StageLine({
  stage,
  tool,
}: {
  stage: Stage | null
  tool: string | null
}) {
  const message =
    (tool && TOOL_MESSAGES[tool]) ||
    (stage ? STAGE_MESSAGES[stage] : "Thinking…")
  return (
    <p
      role="status"
      className="flex items-center gap-2 text-sm text-muted-foreground"
    >
      <LoaderCircle className="size-4 animate-spin" aria-hidden />
      {message}
    </p>
  )
}
