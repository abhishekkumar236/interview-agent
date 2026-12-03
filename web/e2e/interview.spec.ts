import { expect, test } from "@playwright/test"

import { FakeInterviewServer, INTERVIEW_ID, QUESTIONS } from "./fake-interview"
import { withVoiceMode } from "./support"

// These tests type their answers; voice answers are in voice.spec.ts.
test.beforeEach(async ({ page }) => {
  await withVoiceMode(page, false)
})

test("a whole interview: start, answer three questions, read the summary", async ({
  page,
}) => {
  const server = new FakeInterviewServer(3)
  await server.install(page)

  await page.goto("/interviews/new")
  await expect(page.getByLabel("Resume")).toContainText("Meera Iyer – Resume")
  await page.getByRole("radio", { name: "3" }).click()
  await page.getByRole("button", { name: "Start interview" }).click()

  await expect(page).toHaveURL(new RegExp(`/interviews/${INTERVIEW_ID}$`))
  await expect(page.getByText(QUESTIONS[0])).toBeVisible()

  const answers = [
    "I moved 40% of the TV budget to paid social after a two-week holdout test showed cheaper sign-ups.",
    "Probably revenue.",
    "Hire a performance lead first, then an analyst, then content and partnerships.",
  ]
  for (const [index, answer] of answers.entries()) {
    await page.getByLabel("Your answer").fill(answer)
    await page.getByRole("button", { name: "Send answer" }).click()
    // The answered question now shows its feedback and score.
    const card = page.locator(`#question-${index + 1}`)
    await expect(card.getByText("Feedback")).toBeVisible()
    await expect(card.getByText(answer)).toBeVisible()
  }

  await expect(
    page.getByRole("heading", { name: "Interview results" }),
  ).toBeVisible()
  await expect(page.getByText("Interview summary")).toBeVisible()
  await expect(page.getByText("3.7")).toBeVisible() // (4 + 2 + 5) / 3
  await expect(page.getByLabel("Your answer")).toHaveCount(0)

  // The progress rail (desktop) shows every score.
  const rail = page.getByRole("complementary")
  await expect(rail.getByText("4/5")).toBeVisible()
  await expect(rail.getByText("2/5")).toBeVisible()
  await expect(rail.getByText("5/5")).toBeVisible()
})

test("a failed evaluation keeps the typed answer, and Retry sends it again", async ({
  page,
}) => {
  const server = new FakeInterviewServer(3)
  await server.install(page)
  server.failNextAnswer = true

  await page.goto(`/interviews/${INTERVIEW_ID}`)
  await expect(page.getByText(QUESTIONS[0])).toBeVisible()

  const answer =
    "We ran weekly cohort reviews and cut the worst-performing channel."
  await page.getByLabel("Your answer").fill(answer)
  await page.getByRole("button", { name: "Send answer" }).click()

  await expect(page.getByText("That step didn't finish")).toBeVisible()
  await expect(
    page.getByText("The assistant took too long to answer."),
  ).toBeVisible()
  await expect(page.getByLabel("Your answer")).toHaveValue(answer)

  await page.getByRole("button", { name: "Retry" }).click()

  await expect(page.locator("#question-1").getByText("Feedback")).toBeVisible()
  await expect(page.getByText(QUESTIONS[1])).toBeVisible()
  await expect(page.getByLabel("Your answer")).toHaveValue("") // cleared once evaluated
})
