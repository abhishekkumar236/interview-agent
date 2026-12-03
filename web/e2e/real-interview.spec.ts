import { expect, test, type Locator, type Page } from "@playwright/test"

/**
 * Optional smoke test with the real model (Gemini) and the real worker: a whole
 * 3-question interview through the browser. Costs model calls, so it only runs with
 * REAL_LLM=1. Saves screenshots to test-results/screens for a visual check.
 */
test.skip(!process.env.REAL_LLM, "set REAL_LLM=1 to run against the real model")
test.setTimeout(5 * 60_000)

const RESUME = `Meera Iyer – Senior Performance Marketer, Kestrel Foods (2021–now).
Led a team of five across paid social, search and creator partnerships. Cut customer acquisition
cost by 28% in a year by moving budget from TV to paid social after a two-week holdout test.
Built weekly cohort dashboards in SQL and Looker. Earlier: growth analyst at Brightline Travel,
where referral sign-ups grew 3x after a redesign of the invite flow. MBA, IIM Bangalore (2018).`

const JOB = `Growth Marketing Lead, Northwind Pay (payments, Bengaluru). Own user acquisition across
paid social, search, referrals and partnerships; build a team of four. Requires 6+ years in growth or
performance marketing, strong analytics (SQL a plus), budgets above 2 crore rupees, and a record of
lowering acquisition cost. Regulated-industry experience (lending, insurance) is a plus.`

const ANSWERS = [
  "At Kestrel, CAC rose 15% a quarter. I ran a two-week holdout that showed paid social brought sign-ups 35% cheaper than TV, moved 40% of the TV budget there, and set up weekly cohort reviews. CAC fell 28% in a year while new customers grew 18%.",
  "I'd look at the numbers and figure it out.",
  "I'd hire a performance lead first, then an analyst to own attribution, then partnerships. In the first 30 days I'd audit channels and set targets, by day 60 run two experiments per channel, and by day 90 have a weekly growth review with finance.",
]

/**
 * Waits for `target`. The free model tier sometimes answers 503 (TD-21: no automatic
 * retries yet); then the room shows "That step didn't finish" and a user would press
 * Retry, so this does the same, at most twice.
 */
async function visibleWithRetry(page: Page, target: Locator) {
  const retry = page.getByRole("button", { name: "Retry" })
  const deadline = Date.now() + 90_000
  let retries = 0
  while (Date.now() < deadline) {
    if (await target.isVisible()) return
    if (retries < 2 && (await retry.isVisible())) {
      retries++
      console.log(`model step failed; pressing Retry (${retries})`)
      await retry.click()
    }
    await page.waitForTimeout(500)
  }
  await expect(target).toBeVisible()
}

async function shot(page: Page, name: string) {
  await page.screenshot({
    path: `test-results/screens/${name}.png`,
    fullPage: true,
  })
}

test("a real interview with the real model", async ({ page, request }) => {
  for (const [kind, title, text] of [
    ["resume", "Meera Iyer – Resume", RESUME],
    ["job_description", "Growth Marketing Lead – Northwind Pay", JOB],
  ] as const) {
    const created = await request.post("/api/v1/documents/text", {
      data: { kind, title, text },
    })
    expect(created.ok(), await created.text()).toBe(true)
  }
  await page.goto("/documents")
  await expect(page.getByText("Ready")).toHaveCount(2, { timeout: 60_000 })
  await shot(page, "documents-desktop")

  await page.goto("/interviews/new")
  await page.getByRole("radio", { name: "3" }).click()
  await shot(page, "new-interview-desktop")
  await page.getByRole("button", { name: "Start interview" }).click()

  // Question 1 by voice: the fake microphone plays a recorded answer (playwright.config.ts)
  // and the real model transcribes it.
  const answerButton = page.getByRole("button", { name: "Answer", exact: true })
  await visibleWithRetry(page, answerButton)
  await shot(page, "question-voice-desktop")
  await answerButton.click()
  await expect(page.getByText("Recording")).toBeVisible()
  await page.waitForTimeout(15_000) // the clip is 15.7 s; stop before it loops
  await shot(page, "recording-desktop")
  await page.getByRole("button", { name: "Stop and send" }).click()
  const first = page.locator("#question-1")
  await visibleWithRetry(page, first.getByText("Feedback"))
  // What Gemini heard, in the saved answer itself.
  const heard = first.getByRole("region", { name: "Answer to question 1" })
  await expect(heard).toContainText(/I ran a two-week holdout test/i)
  // Spoken answers are judged on meaning: a misheard name ("Castrol Foods" for
  // "Kestrel Foods", from this robotic test voice) must not show up in the feedback.
  const feedback = first.getByRole("region", { name: "Feedback" })
  await expect(feedback).not.toContainText(/misnam|misspel|castr[oa]l/i)
  console.log(`heard: ${(await heard.innerText()).replace(/\s+/g, " ")}`)
  await shot(page, "voice-answered-desktop")

  // Questions 2 and 3 typed.
  for (const [index, answer] of ANSWERS.slice(1).entries()) {
    const number = index + 2
    await visibleWithRetry(
      page,
      page.getByRole("button", { name: "Type instead" }),
    )
    await page.getByRole("button", { name: "Type instead" }).click()
    const composer = page.getByLabel("Your answer")
    await composer.fill(answer)
    await page.getByRole("button", { name: "Send answer" }).click()
    await visibleWithRetry(
      page,
      page.locator(`#question-${number}`).getByText("Feedback"),
    )
  }

  await visibleWithRetry(page, page.getByText("Interview summary"))
  await shot(page, "results-desktop")
  await page.setViewportSize({ width: 375, height: 812 })
  await shot(page, "results-phone")
  await page.goto("/dashboard")
  await expect(page.getByText("Interviews completed")).toBeVisible()
  await shot(page, "dashboard-phone")
  await page.setViewportSize({ width: 1280, height: 800 })
  await shot(page, "dashboard-desktop")
})
