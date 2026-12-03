"use client"

import { Keyboard, Mic, Square, X } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"

import { useRecorder } from "./use-recorder"

/** The API accepts ~5 minutes of audio; stopping at 4 leaves room and matches the hint. */
export const MAX_ANSWER_SECONDS = 240

/**
 * Answer by speaking: press Answer, speak, press Stop and send. The recording goes
 * straight to the interviewer (you chose "send when you stop"). It also stops by itself
 * at 4 minutes, and sends what it has.
 */
export function VoiceComposer({
  disabled,
  onRecorded,
  onStartRecording,
  onTypeInstead,
}: {
  disabled: boolean
  onRecorded: (wav: Blob) => void
  onStartRecording: () => void
  onTypeInstead: () => void
}) {
  const recorder = useRecorder({
    maxSeconds: MAX_ANSWER_SECONDS,
    onAutoStop: onRecorded,
  })

  async function stopAndSend() {
    const wav = await recorder.stop()
    if (wav) onRecorded(wav)
  }

  if (recorder.status === "recording" || recorder.status === "preparing") {
    return (
      <div className="space-y-3 rounded-lg border bg-muted/40 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p
            className="flex items-center gap-2 text-sm font-medium"
            role="status"
          >
            <span className="relative flex size-2.5">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-destructive/60 motion-reduce:animate-none" />
              <span className="relative inline-flex size-2.5 rounded-full bg-destructive" />
            </span>
            {recorder.status === "preparing" ? "Sending…" : "Recording"}
          </p>
          <p className="numeric text-xs text-muted-foreground">
            {clock(recorder.seconds)} / {clock(MAX_ANSWER_SECONDS)}
          </p>
        </div>
        {/* How loud the microphone hears you, so you know it's working. */}
        <div
          className="h-1.5 overflow-hidden rounded-full bg-muted"
          role="meter"
          aria-label="Microphone level"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(recorder.level * 100)}
        >
          <div
            className="h-full rounded-full bg-primary transition-[width] duration-100"
            style={{ width: `${Math.round(recorder.level * 100)}%` }}
          />
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            variant="ghost"
            onClick={recorder.cancel}
            disabled={recorder.status === "preparing"}
          >
            <X aria-hidden /> Cancel
          </Button>
          <Button
            onClick={stopAndSend}
            disabled={recorder.status === "preparing"}
          >
            <Square aria-hidden /> Stop and send
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {recorder.error ? (
        <Alert variant="destructive">
          <AlertDescription>{recorder.error}</AlertDescription>
        </Alert>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-pretty text-muted-foreground">
          Press Answer and speak. Your answer is sent when you stop.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={onTypeInstead}>
            <Keyboard aria-hidden /> Type instead
          </Button>
          <Button
            size="lg"
            disabled={disabled || recorder.status === "starting"}
            onClick={() => {
              onStartRecording()
              void recorder.start()
            }}
          >
            <Mic aria-hidden />{" "}
            {recorder.status === "starting" ? "Starting…" : "Answer"}
          </Button>
        </div>
      </div>
    </div>
  )
}

/** 75 -> "1:15" */
function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}
