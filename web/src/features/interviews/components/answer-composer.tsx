"use client"

import { Mic, SendHorizontal } from "lucide-react"
import { useState, type KeyboardEvent } from "react"

import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"

const MAX_CHARS = 5000 // the API's limit (about 10 minutes of speaking)

export function AnswerComposer({
  disabled,
  onSubmit,
  value,
  onChange,
  onUseVoice,
}: {
  disabled: boolean
  onSubmit: (answer: string) => void
  value: string
  onChange: (value: string) => void
  /** Switches back to answering by voice (only shown in voice mode). */
  onUseVoice?: () => void
}) {
  const [touched, setTouched] = useState(false)
  const trimmed = value.trim()
  const canSubmit = !disabled && trimmed.length > 0 && value.length <= MAX_CHARS

  function submit() {
    setTouched(true)
    if (canSubmit) onSubmit(trimmed)
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      <label htmlFor="answer" className="sr-only">
        Your answer
      </label>
      <Textarea
        id="answer"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={onKeyDown}
        disabled={disabled}
        maxLength={MAX_CHARS}
        placeholder="Answer as you would in the interview. Specific examples and results score best."
        className="min-h-36 resize-y bg-card"
        aria-invalid={touched && trimmed.length === 0}
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="numeric text-xs text-muted-foreground">
          {value.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}
          <span className="ml-3 hidden sm:inline">Ctrl + Enter to send</span>
        </p>
        <div className="flex flex-wrap gap-2">
          {onUseVoice ? (
            <Button type="button" variant="ghost" onClick={onUseVoice}>
              <Mic aria-hidden /> Answer by voice
            </Button>
          ) : null}
          <Button type="submit" disabled={!canSubmit}>
            Send answer <SendHorizontal aria-hidden />
          </Button>
        </div>
      </div>
    </form>
  )
}
