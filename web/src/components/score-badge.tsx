import { cn } from "@/lib/utils"
import { formatScore } from "@/lib/format"

/** 4-5 good, 3 middling, 1-2 weak. Colour is a hint; the number is always shown. */
export function scoreTone(
  score: number,
): "success" | "warning" | "destructive" {
  if (score >= 4) return "success"
  if (score >= 3) return "warning"
  return "destructive"
}

const TONE_CLASSES = {
  success: "border-success/25 bg-success/10 text-success",
  warning: "border-warning/30 bg-warning/10 text-warning",
  destructive: "border-destructive/25 bg-destructive/10 text-destructive",
}

export function ScoreBadge({
  score,
  outOf = 5,
  size = "sm",
  className,
}: {
  score: number | null | undefined
  outOf?: number
  size?: "sm" | "lg"
  className?: string
}) {
  if (score === null || score === undefined) {
    return (
      <span className={cn("numeric text-muted-foreground", className)}>–</span>
    )
  }
  return (
    <span
      className={cn(
        "numeric inline-flex items-baseline gap-0.5 rounded-md border font-medium",
        TONE_CLASSES[scoreTone(score)],
        size === "sm" ? "px-1.5 py-0.5 text-xs" : "px-2.5 py-1 text-2xl",
        className,
      )}
    >
      {Number.isInteger(score) ? score : formatScore(score)}
      <span
        className={cn(
          "opacity-60",
          size === "sm" ? "text-[0.65rem]" : "text-sm",
        )}
      >
        /{outOf}
      </span>
    </span>
  )
}
