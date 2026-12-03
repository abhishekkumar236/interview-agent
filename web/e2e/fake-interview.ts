import type { Page, Route } from "@playwright/test"

/**
 * A stand-in for the interview endpoints, so the interview room can be tested without
 * a language model: same JSON shapes and SSE events as the API, with scripted content.
 * Everything else still goes to the real stack.
 */

export const INTERVIEW_ID = "0197a0b0-0000-7000-8000-00000000abcd"
const RESUME_ID = "0197a0b0-0000-7000-8000-0000000000a1"
const JOB_ID = "0197a0b0-0000-7000-8000-0000000000b2"

// The second question carries a long unbroken token, to prove long words wrap
// instead of pushing the page sideways.
export const QUESTIONS = [
  "At Kestrel Foods you cut acquisition cost by 28 percent. How did you decide where to move the budget?",
  "Northwind's referral programme is tracked at https://northwind-pay.example/referrals/dashboard/acquisition-cost-by-channel-and-cohort-2026 — which metric would you report to the CEO first, and why?",
  "How would you build a growth team of four in your first ninety days?",
]
export const SCORES = [4, 2, 5]

type Turn = {
  number: number
  question: string
  answer: string | null
  evaluation: Evaluation | null
  asked_at: string
  answered_at: string | null
}
type Evaluation = {
  score: number
  strengths: string[]
  improvements: string[]
  stronger_answer: string
}

export class FakeInterviewServer {
  status:
    | "ready_for_question"
    | "awaiting_answer"
    | "ready_for_summary"
    | "completed" = "ready_for_question"
  turns: Turn[] = []
  summary: Record<string, unknown> | null = null
  failNextAnswer = false
  /** What the "transcriber" hears in any spoken answer. */
  transcript =
    "At Kestrel Foods I ran a two-week holdout and cut acquisition cost by 28 percent."
  /** Each spoken answer received: the WAV's format, read from its header. */
  audioReceived: { bytes: number; sampleRate: number; channels: number }[] = []
  private planned = false

  constructor(readonly questionCount = 3) {}

  async install(page: Page): Promise<void> {
    await page.route(
      (url) =>
        url.pathname === "/api/v1/documents" ||
        url.pathname.startsWith("/api/v1/interviews"),
      (route) => this.handle(route),
    )
  }

  /** Jump straight to a finished interview (for layout tests). */
  complete(): this {
    this.turns = QUESTIONS.slice(0, this.questionCount).map((question, i) => ({
      number: i + 1,
      question,
      answer: `My answer to question ${i + 1}: ${"a".repeat(120)}`,
      evaluation: evaluation(SCORES[i] ?? 3),
      asked_at: now(),
      answered_at: now(),
    }))
    this.status = "completed"
    this.summary = summary(this.turns)
    this.planned = true
    return this
  }

  private async handle(route: Route): Promise<void> {
    const request = route.request()
    const { pathname } = new URL(request.url())
    const method = request.method()

    if (pathname === "/api/v1/documents") {
      const kind = new URL(request.url()).searchParams.get("kind") ?? "resume"
      return json(route, 200, {
        items: [document(kind)],
        limit: 100,
        offset: 0,
        has_more: false,
      })
    }
    if (pathname === "/api/v1/interviews" && method === "POST") {
      return json(route, 201, this.interview())
    }
    if (pathname === "/api/v1/interviews" && method === "GET") {
      return json(route, 200, {
        items: [this.listItem()],
        limit: 20,
        offset: 0,
        has_more: false,
      })
    }
    if (pathname === `/api/v1/interviews/${INTERVIEW_ID}`) {
      return json(route, 200, this.interview())
    }
    if (pathname.endsWith("/continue")) return sse(route, this.continueEvents())
    if (pathname.endsWith("/answers/audio")) {
      const body = request.postDataBuffer() ?? Buffer.alloc(0)
      // Multipart: the field's value follows its headers and a blank line.
      const number = Number(
        /name="question_number"\r\n\r\n(\d+)/.exec(
          body.toString("latin1"),
        )?.[1],
      )
      const wav = body.indexOf("RIFF")
      if (wav === -1 || body.toString("latin1", wav + 8, wav + 12) !== "WAVE") {
        return json(route, 415, {
          type: "about:blank",
          title: "Send the spoken answer as WAV audio.",
          status: 415,
          code: "unsupported_audio",
        })
      }
      this.audioReceived.push({
        bytes: body.length,
        channels: body.readUInt16LE(wav + 22),
        sampleRate: body.readUInt32LE(wav + 24),
      })
      const events = [
        event("status", { stage: "transcribing", tool: null }),
        event("transcript", { number, text: this.transcript }),
        ...this.answerEvents(number, this.transcript),
      ]
      return sse(route, events)
    }
    if (pathname.endsWith("/answers")) {
      const body = request.postDataJSON() as {
        question_number: number
        answer: string
      }
      return sse(route, this.answerEvents(body.question_number, body.answer))
    }
    return route.continue()
  }

  private continueEvents(): string[] {
    const events: string[] = []
    if (this.status === "ready_for_question") {
      if (!this.planned) {
        events.push(event("status", { stage: "planning", tool: null }))
        this.planned = true
      }
      events.push(...this.ask())
    } else if (this.status === "ready_for_summary") {
      events.push(...this.finish())
    }
    events.push(event("done", {}))
    return events
  }

  private answerEvents(number: number, answer: string): string[] {
    const events = [event("status", { stage: "evaluating", tool: null })]
    if (this.failNextAnswer) {
      this.failNextAnswer = false
      events.push(
        event("error", {
          type: "about:blank",
          title: "The assistant took too long to answer.",
          status: 504,
          code: "llm_timeout",
        }),
      )
      return events
    }
    const turn = this.turns[number - 1]
    turn.answer = answer
    turn.evaluation = evaluation(SCORES[number - 1] ?? 3)
    turn.answered_at = now()
    events.push(event("evaluation", { number, ...turn.evaluation }))
    if (number < this.questionCount) {
      this.status = "ready_for_question"
      events.push(...this.ask())
    } else {
      this.status = "ready_for_summary"
      events.push(...this.finish())
    }
    events.push(event("done", {}))
    return events
  }

  private ask(): string[] {
    const number = this.turns.length + 1
    const text = QUESTIONS[number - 1]
    this.turns.push({
      number,
      question: text,
      answer: null,
      evaluation: null,
      asked_at: now(),
      answered_at: null,
    })
    this.status = "awaiting_answer"
    const tokens = text.match(/\S+\s*/g) ?? [text]
    return [
      event("status", { stage: "searching", tool: "search_resume" }),
      ...tokens.map((piece) => event("token", { text: piece })),
      event("question", { number, total: this.questionCount, text }),
    ]
  }

  private finish(): string[] {
    this.status = "completed"
    this.summary = summary(this.turns)
    return [
      event("status", { stage: "summarising", tool: null }),
      event("summary", this.summary),
    ]
  }

  private listItem() {
    const answered = this.turns.filter((turn) => turn.evaluation).length
    return {
      id: INTERVIEW_ID,
      status: this.status,
      focus: "mixed",
      question_count: this.questionCount,
      current_number:
        this.status === "awaiting_answer" ? answered + 1 : answered,
      overall_score: this.summary
        ? (this.summary.overall_score as number)
        : null,
      resume_id: RESUME_ID,
      job_description_id: JOB_ID,
      created_at: "2026-12-02T09:30:00Z",
      completed_at: this.status === "completed" ? now() : null,
    }
  }

  private interview() {
    return { ...this.listItem(), summary: this.summary, turns: this.turns }
  }
}

function evaluation(score: number): Evaluation {
  return {
    score,
    strengths: ["Specific numbers", "Clear structure"],
    improvements: ["Say what you did personally before the result"],
    stronger_answer:
      "Name the channel you cut, the test you ran to prove the shift, and the result in the first quarter.",
  }
}

function summary(turns: Turn[]) {
  const scores = turns.map((turn) => turn.evaluation?.score ?? 0)
  const mean = scores.reduce((a, b) => a + b, 0) / scores.length
  return {
    summary:
      "You back your claims with numbers and stay on topic. The weaker answer lacked a concrete example.",
    top_strengths: ["Quantified results", "Calm, structured answers"],
    focus_areas: [
      "Lead with your own actions",
      "Prepare one example per requirement",
    ],
    overall_score: Math.round(mean * 10) / 10,
  }
}

function document(kind: string) {
  return {
    id: kind === "resume" ? RESUME_ID : JOB_ID,
    kind,
    title:
      kind === "resume"
        ? "Meera Iyer – Resume"
        : "Growth Marketing Lead – Northwind Pay",
    filename: null,
    content_type: "text/plain",
    size_bytes: 2048,
    status: "ready",
    failure_code: null,
    chunk_count: 3,
    created_at: "2026-12-01T10:00:00Z",
    processed_at: "2026-12-01T10:00:04Z",
  }
}

const now = () => new Date().toISOString()
const event = (name: string, data: unknown) =>
  `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`
const json = (route: Route, status: number, body: unknown) =>
  route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
const sse = (route: Route, events: string[]) =>
  route.fulfill({
    status: 200,
    contentType: "text/event-stream",
    body: events.join(""),
  })
