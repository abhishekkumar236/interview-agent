import { z } from "zod"

import { send } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import { readSse } from "@/lib/sse"

// The events /continue and /answers stream (see the API's route docs). Validated here,
// like any data crossing a boundary: an unexpected shape is an error, not a crash later.
const evaluationFields = {
  score: z.number().int().min(1).max(5),
  strengths: z.array(z.string()),
  improvements: z.array(z.string()),
  stronger_answer: z.string(),
}

const problemSchema = z.object({
  title: z.string(),
  status: z.number(),
  code: z.string(),
})

export const streamEventSchema = z.discriminatedUnion("event", [
  z.object({
    event: z.literal("status"),
    data: z.object({
      stage: z.enum([
        "planning",
        "searching",
        "transcribing",
        "evaluating",
        "summarising",
      ]),
      tool: z.string().nullable(),
    }),
  }),
  z.object({ event: z.literal("token"), data: z.object({ text: z.string() }) }),
  z.object({
    event: z.literal("transcript"),
    data: z.object({ number: z.number(), text: z.string() }),
  }),
  z.object({
    event: z.literal("question"),
    data: z.object({ number: z.number(), total: z.number(), text: z.string() }),
  }),
  z.object({
    event: z.literal("evaluation"),
    data: z.object({ number: z.number(), ...evaluationFields }),
  }),
  z.object({
    event: z.literal("summary"),
    data: z.object({
      overall_score: z.number(),
      summary: z.string(),
      top_strengths: z.array(z.string()),
      focus_areas: z.array(z.string()),
    }),
  }),
  z.object({ event: z.literal("error"), data: problemSchema }),
  z.object({ event: z.literal("done"), data: z.object({}) }),
])

export type StreamEvent = z.infer<typeof streamEventSchema>

export type StepRequest =
  | { kind: "continue" }
  | { kind: "answer"; questionNumber: number; answer: string }
  | { kind: "voice"; questionNumber: number; audio: Blob }

/**
 * Runs one interview step and yields its events. A refusal before streaming starts
 * (409 busy, 404, 429) throws ApiError; a failure during the stream arrives as an
 * `error` event, which is turned into an ApiError here too, so callers handle one thing.
 */
export async function* runStep(
  interviewId: string,
  request: StepRequest,
  signal: AbortSignal,
): AsyncGenerator<Exclude<StreamEvent, { event: "error" }>> {
  const base = `/api/v1/interviews/${encodeURIComponent(interviewId)}`
  const response = await send(...stepRequest(base, request, signal))

  for await (const message of readSse(response)) {
    const parsed = streamEventSchema.safeParse(message)
    if (!parsed.success) continue // an event this version doesn't know: skip, don't break
    if (parsed.data.event === "error") {
      const problem = parsed.data.data
      throw new ApiError(problem.status, problem.code, problem.title)
    }
    yield parsed.data
  }
}

function stepRequest(
  base: string,
  request: StepRequest,
  signal: AbortSignal,
): [string, RequestInit] {
  switch (request.kind) {
    case "continue":
      return [`${base}/continue`, { method: "POST", signal }]
    case "answer":
      return [
        `${base}/answers`,
        {
          method: "POST",
          signal,
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            question_number: request.questionNumber,
            answer: request.answer,
          }),
        },
      ]
    case "voice": {
      const form = new FormData()
      form.set("question_number", String(request.questionNumber))
      form.set("audio", request.audio, "answer.wav")
      return [`${base}/answers/audio`, { method: "POST", signal, body: form }]
    }
  }
}
