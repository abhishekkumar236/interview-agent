"use client"

import { ArrowLeft, Mic, MicOff, Volume2 } from "lucide-react"
import Link from "next/link"
import { useEffect, useRef, useState } from "react"

import { ErrorState } from "@/components/error-state"
import { PageHeader } from "@/components/page-header"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api/errors"
import { cn } from "@/lib/utils"

import { FOCUS_LABELS, STATUS_LABELS, type Interview } from "../api"
import { useInterviewSession } from "../use-interview-session"
import { canSpeak, useSpeech } from "../voice/use-speech"
import { useVoiceMode } from "../voice/use-voice-mode"
import { VoiceComposer } from "../voice/voice-composer"
import { AnswerComposer } from "./answer-composer"
import { ProgressBar, ProgressRail } from "./progress-rail"
import { StageLine } from "./stage-line"
import { SummaryCard } from "./summary-card"
import { TurnCard } from "./turn-card"

export function InterviewRoom({ id }: { id: string }) {
  const { interview, live, answer, answerByVoice, retry } =
    useInterviewSession(id)
  const voice = useVoiceMode()
  const speech = useSpeech()
  const [draftAnswer, setDraftAnswer] = useState("")
  // "Type instead" applies to one question; the next one is asked by voice again.
  const [typingFor, setTypingFor] = useState<number | null>(null)

  // Clear the box once its answer has been evaluated, not before: if the step fails
  // first, the typed answer must still be there to send again.
  const evaluatedCount =
    interview.data?.turns.filter((turn) => turn.evaluation).length ?? 0
  const [clearedAt, setClearedAt] = useState(evaluatedCount)
  if (evaluatedCount !== clearedAt) {
    setClearedAt(evaluatedCount)
    setDraftAnswer("")
  }

  // In voice mode, read each new question aloud once (the text stays on screen).
  const waitingTurn =
    interview.data?.status === "awaiting_answer"
      ? interview.data.turns.at(-1)
      : undefined
  const spokenFor = useRef<string | null>(null)
  const { speak, cancel: stopSpeaking } = speech
  useEffect(() => {
    if (!voice.enabled || !waitingTurn || live.running) return
    const key = `${id}:${waitingTurn.number}`
    if (spokenFor.current === key) return
    spokenFor.current = key
    speak(waitingTurn.question)
  }, [id, voice.enabled, waitingTurn, live.running, speak])

  if (interview.isPending) return <RoomSkeleton />
  if (interview.isError) {
    if (interview.error instanceof ApiError && interview.error.status === 404) {
      return <InterviewNotFound />
    }
    return (
      <ErrorState error={interview.error} onRetry={() => interview.refetch()} />
    )
  }

  const data = interview.data
  const answered = data.turns.filter((turn) => turn.evaluation)
  const waiting = waitingTurn
  const completed = data.status === "completed"
  const askingNext = live.running && live.lastRequest?.kind === "continue"
  const byVoice = voice.enabled && waiting && typingFor !== waiting.number

  function send(text: string) {
    if (waiting) void answer(waiting.number, text)
  }

  function toggleVoice() {
    if (voice.enabled) stopSpeaking()
    voice.setEnabled(!voice.enabled)
  }

  return (
    <div>
      <Button
        asChild
        variant="ghost"
        size="sm"
        className="mb-2 -ml-2 text-muted-foreground"
      >
        <Link href="/interviews">
          <ArrowLeft aria-hidden /> Interviews
        </Link>
      </Button>
      <PageHeader
        title={headerTitle(data)}
        description={`${FOCUS_LABELS[data.focus]} · ${data.question_count} questions`}
        actions={
          <>
            {voice.available && !completed ? (
              <Button
                variant="outline"
                size="sm"
                aria-pressed={voice.enabled}
                onClick={toggleVoice}
              >
                {voice.enabled ? <Mic aria-hidden /> : <MicOff aria-hidden />}
                Voice {voice.enabled ? "on" : "off"}
              </Button>
            ) : null}
            <Badge variant={completed ? "secondary" : "outline"}>
              {STATUS_LABELS[data.status]}
            </Badge>
          </>
        }
      />

      <div className="mb-6 lg:hidden">
        <ProgressBar interview={data} />
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_14rem]">
        <div className="min-w-0 space-y-4">
          {completed && data.summary ? (
            <SummaryCard summary={data.summary} />
          ) : null}

          {answered.map((turn) => (
            <TurnCard
              key={turn.number}
              turn={turn}
              total={data.question_count}
            />
          ))}

          {!completed ? (
            <ActiveQuestion
              number={waiting?.number ?? data.current_number + 1}
              total={data.question_count}
              label={
                data.status === "ready_for_summary" ? "Your summary" : undefined
              }
              text={live.draft || waiting?.question || ""}
              streaming={live.running && live.draft.length > 0}
              onPlay={
                waiting && canSpeak()
                  ? () => speak(waiting.question)
                  : undefined
              }
            >
              {live.transcript ? (
                <div className="border-l-2 pl-3">
                  <p className="text-xs text-muted-foreground">You said</p>
                  <p className="mt-1 text-sm break-words whitespace-pre-wrap">
                    {live.transcript}
                  </p>
                </div>
              ) : null}
              {live.running && !live.draft ? (
                <StageLine stage={live.stage} tool={live.tool} />
              ) : null}
              {live.error ? (
                <ErrorState
                  error={live.error}
                  title="That step didn't finish"
                  onRetry={retry}
                />
              ) : null}
              {waiting && !askingNext ? (
                byVoice ? (
                  live.running ? null : (
                    <VoiceComposer
                      disabled={live.running}
                      onStartRecording={stopSpeaking}
                      onRecorded={(wav) =>
                        void answerByVoice(waiting.number, wav)
                      }
                      onTypeInstead={() => setTypingFor(waiting.number)}
                    />
                  )
                ) : (
                  <AnswerComposer
                    value={draftAnswer}
                    onChange={setDraftAnswer}
                    disabled={live.running}
                    onSubmit={send}
                    onUseVoice={
                      voice.enabled ? () => setTypingFor(null) : undefined
                    }
                  />
                )
              ) : null}
            </ActiveQuestion>
          ) : null}
        </div>

        <aside className="hidden lg:block">
          <div className="sticky top-8 space-y-3">
            <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
              Progress
            </p>
            <ProgressRail interview={data} />
          </div>
        </aside>
      </div>
    </div>
  )
}

function ActiveQuestion({
  number,
  total,
  label,
  text,
  streaming,
  onPlay,
  children,
}: {
  number: number
  total: number
  /** Replaces "Question n of N", e.g. while the summary is being written. */
  label?: string
  text: string
  streaming: boolean
  /** Reads the question aloud again; absent when the browser can't speak. */
  onPlay?: () => void
  children: React.ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  // Bring each new question into view (the transcript above it keeps growing).
  useEffect(() => {
    ref.current?.scrollIntoView({ behavior: "smooth", block: "nearest" })
  }, [number])

  return (
    <Card
      ref={ref}
      className="scroll-mt-20 border-primary/40 ring-3 ring-primary/5"
    >
      <CardContent className="space-y-4">
        <div className="flex min-h-7 items-center justify-between gap-3">
          <p className="numeric text-xs text-primary">
            {label ?? `Question ${Math.min(number, total)} of ${total}`}
          </p>
          {onPlay && text && !streaming ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={onPlay}
              className="text-muted-foreground"
            >
              <Volume2 aria-hidden /> Play question
            </Button>
          ) : null}
        </div>
        {text ? (
          <p
            aria-live="polite"
            className={cn(
              "text-lg font-medium text-pretty break-words",
              streaming && "streaming-caret",
            )}
          >
            {text}
          </p>
        ) : null}
        {children}
      </CardContent>
    </Card>
  )
}

function headerTitle(interview: Interview): string {
  if (interview.status === "completed") return "Interview results"
  return "Mock interview"
}

function RoomSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading interview">
      <Skeleton className="h-6 w-48" />
      <Skeleton className="h-4 w-64" />
      <Skeleton className="h-48 w-full" />
    </div>
  )
}

function InterviewNotFound() {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyTitle>Interview not found</EmptyTitle>
        <EmptyDescription>
          It may have been deleted, or the link is incomplete.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button asChild>
          <Link href="/interviews">See your interviews</Link>
        </Button>
      </EmptyContent>
    </Empty>
  )
}
