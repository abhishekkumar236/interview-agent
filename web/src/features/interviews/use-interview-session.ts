"use client"

import { useQueryClient } from "@tanstack/react-query"
import { useCallback, useEffect, useRef, useState } from "react"

import { ApiError } from "@/lib/api/errors"

import { interviewKeys, useInterview } from "./api"
import { runStep, type StepRequest } from "./stream"

export type Stage =
  "planning" | "searching" | "transcribing" | "evaluating" | "summarising"

export type LiveStep = {
  running: boolean
  stage: Stage | null
  tool: string | null
  /** The question as it streams in; empty once it's saved and shown from the query. */
  draft: string
  /** What we heard in a spoken answer, shown until its evaluation is saved. */
  transcript: string | null
  error: unknown
  /** What to send again on "Retry". */
  lastRequest: StepRequest | null
}

const IDLE: LiveStep = {
  running: false,
  stage: null,
  tool: null,
  draft: "",
  transcript: null,
  error: null,
  lastRequest: null,
}

const BUSY_RETRIES = 3
const BUSY_WAIT_MS = 1_500

/**
 * One interview, live. The saved state (questions, answers, evaluations, summary) comes
 * from the interview query, refreshed after each saved event; this hook only keeps what
 * exists while a step runs. When a step is due, it starts by itself.
 */
export function useInterviewSession(id: string) {
  const interview = useInterview(id)
  const queryClient = useQueryClient()
  const [live, setLive] = useState<LiveStep>(IDLE)
  const controller = useRef<AbortController | null>(null)
  const autoStarted = useRef<string | null>(null)

  const refresh = useCallback(
    () => queryClient.invalidateQueries({ queryKey: interviewKeys.detail(id) }),
    [id, queryClient],
  )

  const run = useCallback(
    async (request: StepRequest) => {
      controller.current?.abort()
      const current = new AbortController()
      controller.current = current
      setLive({ ...IDLE, running: true, lastRequest: request })

      for (let attempt = 0; ; attempt++) {
        try {
          for await (const event of runStep(id, request, current.signal)) {
            if (event.event === "status") {
              setLive((s) => ({
                ...s,
                stage: event.data.stage,
                tool: event.data.tool,
              }))
            } else if (event.event === "token") {
              setLive((s) => ({
                ...s,
                stage: null,
                draft: s.draft + event.data.text,
              }))
            } else if (event.event === "transcript") {
              setLive((s) => ({ ...s, transcript: event.data.text }))
            } else if (event.event !== "done") {
              // question / evaluation / summary: saved on the server; show the saved version.
              await refresh()
              if (event.event === "question")
                setLive((s) => ({ ...s, draft: "" }))
              // The answer is done; whatever comes next (question, summary) has its
              // own status, so don't leave "Evaluating your answer…" showing meanwhile.
              if (event.event === "evaluation")
                setLive((s) => ({
                  ...s,
                  transcript: null,
                  stage: null,
                  tool: null,
                }))
            }
          }
          setLive(IDLE)
          void queryClient.invalidateQueries({ queryKey: interviewKeys.list })
          return
        } catch (error) {
          if (current.signal.aborted) return
          const busy =
            error instanceof ApiError && error.code === "interview_busy"
          if (busy && request.kind === "continue" && attempt < BUSY_RETRIES) {
            await new Promise((resolve) => setTimeout(resolve, BUSY_WAIT_MS))
            if (current.signal.aborted) return
            continue
          }
          setLive((s) => ({
            ...s,
            running: false,
            stage: null,
            draft: "",
            error,
          }))
          await refresh() // a step can fail half-way (e.g. evaluated, then the next question failed)
          return
        }
      }
    },
    [id, queryClient, refresh],
  )

  // Leaving the page cancels the step; our proxy then cancels the API call, which frees
  // the interview for the next visit.
  useEffect(
    () => () => {
      controller.current?.abort()
      autoStarted.current = null
    },
    [],
  )

  // A step is due (new interview, or after the last answer): run it once, by itself.
  const status = interview.data?.status
  const position = interview.data?.current_number
  useEffect(() => {
    if (status !== "ready_for_question" && status !== "ready_for_summary")
      return
    const key = `${id}:${position}:${status}`
    if (live.running || live.error || autoStarted.current === key) return
    autoStarted.current = key
    void run({ kind: "continue" })
  }, [id, position, status, live.running, live.error, run])

  const answer = useCallback(
    (questionNumber: number, text: string) =>
      run({ kind: "answer", questionNumber, answer: text }),
    [run],
  )

  const answerByVoice = useCallback(
    (questionNumber: number, audio: Blob) =>
      run({ kind: "voice", questionNumber, audio }),
    [run],
  )

  const retry = useCallback(() => {
    const error = live.error
    // The interview moved on meanwhile (answered in another tab): just show where it is.
    if (
      error instanceof ApiError &&
      ["question_mismatch", "not_awaiting_answer"].includes(error.code)
    ) {
      setLive(IDLE)
      void refresh()
      return
    }
    void run(live.lastRequest ?? { kind: "continue" })
  }, [live.error, live.lastRequest, refresh, run])

  return { interview, live, answer, answerByVoice, retry }
}
