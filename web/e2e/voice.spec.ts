import { expect, test } from "@playwright/test"

import { FakeInterviewServer, INTERVIEW_ID, QUESTIONS } from "./fake-interview"
import { spokenTexts, stubSpeech, withVoiceMode } from "./support"

// The browser has a fake microphone (see playwright.config.ts) that "hears" a recorded
// spoken answer, so the whole voice path runs: record -> convert to WAV -> send -> events.

test.beforeEach(async ({ page }) => {
  await stubSpeech(page)
})

test("the question is read aloud, the spoken answer is sent when you stop", async ({
  page,
}) => {
  const server = new FakeInterviewServer(3)
  await server.install(page)
  await withVoiceMode(page, true)

  await page.goto(`/interviews/${INTERVIEW_ID}`)
  await expect(page.getByText(QUESTIONS[0])).toBeVisible()
  await expect.poll(() => spokenTexts(page)).toEqual([QUESTIONS[0]])

  await page.getByRole("button", { name: "Answer", exact: true }).click()
  await expect(page.getByText("Recording")).toBeVisible()
  await expect(
    page.getByRole("meter", { name: "Microphone level" }),
  ).toBeVisible()
  await page.waitForTimeout(1_500) // speak for a moment
  await page.getByRole("button", { name: "Stop and send" }).click()

  // What we heard, then its feedback, then the next question, read aloud too.
  const card = page.locator("#question-1")
  await expect(card.getByText(server.transcript)).toBeVisible()
  await expect(card.getByText("Feedback")).toBeVisible()
  await expect(page.getByText(QUESTIONS[1])).toBeVisible()
  await expect
    .poll(() => spokenTexts(page))
    .toEqual([QUESTIONS[0], QUESTIONS[1]])

  // The browser turned the recording into the format the API expects.
  expect(server.audioReceived).toHaveLength(1)
  expect(server.audioReceived[0]).toMatchObject({
    sampleRate: 16_000,
    channels: 1,
  })
  expect(server.audioReceived[0].bytes).toBeGreaterThan(16_000) // ~1.5 s of audio
})

test("you can switch to typing for one question, and back", async ({
  page,
}) => {
  const server = new FakeInterviewServer(3)
  await server.install(page)
  await withVoiceMode(page, true)
  await page.goto(`/interviews/${INTERVIEW_ID}`)

  await page.getByRole("button", { name: "Type instead" }).click()
  await expect(page.getByLabel("Your answer")).toBeVisible()
  await page.getByRole("button", { name: "Answer by voice" }).click()
  await expect(
    page.getByRole("button", { name: "Answer", exact: true }),
  ).toBeVisible()

  await page.getByRole("button", { name: "Type instead" }).click()
  await page
    .getByLabel("Your answer")
    .fill("Typed answer about the holdout test.")
  await page.getByRole("button", { name: "Send answer" }).click()

  await expect(page.locator("#question-1").getByText("Feedback")).toBeVisible()
  // The next question is asked by voice again.
  await expect(
    page.getByRole("button", { name: "Answer", exact: true }),
  ).toBeVisible()
})

test("a blocked microphone explains itself, and typing still works", async ({
  page,
}) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("denied", "NotAllowedError"))
  })
  await new FakeInterviewServer(3).install(page)
  await withVoiceMode(page, true)
  await page.goto(`/interviews/${INTERVIEW_ID}`)

  await page.getByRole("button", { name: "Answer", exact: true }).click()

  await expect(page.getByText(/Microphone access is blocked/)).toBeVisible()
  await page.getByRole("button", { name: "Type instead" }).click()
  await expect(page.getByLabel("Your answer")).toBeVisible()
})

test("voice off: nothing is spoken, answers are typed, and the choice is remembered", async ({
  page,
}) => {
  await new FakeInterviewServer(3).install(page)
  await page.goto(`/interviews/${INTERVIEW_ID}`)
  await page.getByRole("button", { name: "Voice on" }).click()

  await expect(page.getByRole("button", { name: "Voice off" })).toBeVisible()
  await expect(page.getByLabel("Your answer")).toBeVisible()

  await page.reload()
  await expect(page.getByText(QUESTIONS[0])).toBeVisible()
  await expect(page.getByRole("button", { name: "Voice off" })).toBeVisible()
  await expect(page.getByLabel("Your answer")).toBeVisible()
  // Only the first visit (voice still on then) read the question aloud.
  expect(await spokenTexts(page)).toEqual([])
})
