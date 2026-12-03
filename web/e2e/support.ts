import { expect, type Page } from "@playwright/test"

export const AUTH_DIR = "e2e/.auth"
export const STATE_FILE = `${AUTH_DIR}/user.json`
export const CREDENTIALS_FILE = `${AUTH_DIR}/credentials.json`
export const PASSWORD = "practice makes progress"

export function uniqueEmail(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@example.com`
}

export const VIEWPORTS = {
  phone: { width: 375, height: 812 },
  tablet: { width: 768, height: 1024 },
  desktop: { width: 1280, height: 800 },
} as const

/**
 * Fails if anything makes the page scroll sideways, and names the elements that stick out.
 * (A wide table or long word should scroll or wrap inside its own box instead.)
 */
export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const report = await page.evaluate(() => {
    const width = document.documentElement.clientWidth
    const overflow = document.documentElement.scrollWidth - width
    const culprits = [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((element) => {
        const box = element.getBoundingClientRect()
        return box.width > 0 && box.right > width + 1
      })
      .slice(0, 5)
      .map(
        (element) =>
          `${element.tagName.toLowerCase()}.${element.className.toString().slice(0, 60)}`,
      )
    return { overflow, culprits }
  })
  expect(
    report.overflow,
    `overflowing: ${report.culprits.join(" | ")}`,
  ).toBeLessThanOrEqual(0)
}

/** Every same-site link on the page must lead somewhere that isn't an error. */
export async function expectInternalLinksWork(page: Page): Promise<void> {
  const hrefs = await page.$$eval("a[href^='/']", (links) => [
    ...new Set(links.map((link) => link.getAttribute("href") ?? "")),
  ])
  for (const href of hrefs) {
    const response = await page.request.get(href, { maxRedirects: 5 })
    expect(response.status(), `link ${href}`).toBeLessThan(400)
  }
}

/**
 * Replaces the browser's voice with a recorder, so a test can check what was spoken:
 * `await spokenTexts(page)`. (Headless browsers have no real voices to listen to.)
 */
export async function stubSpeech(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const spoken: string[] = []
    Object.assign(window, { __spoken: spoken })
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: {
        speak(utterance: SpeechSynthesisUtterance) {
          spoken.push(utterance.text)
          setTimeout(
            () => utterance.onend?.(new Event("end") as SpeechSynthesisEvent),
            10,
          )
        },
        cancel() {},
        getVoices: () => [],
        addEventListener() {},
        removeEventListener() {},
      },
    })
  })
}

export async function spokenTexts(page: Page): Promise<string[]> {
  return page.evaluate(
    () => (window as unknown as { __spoken: string[] }).__spoken,
  )
}

/** Starts the page with voice mode off (as if the user switched it off before). */
export async function withVoiceMode(page: Page, on: boolean): Promise<void> {
  await page.addInitScript(
    (value) => {
      window.localStorage.setItem("interview-voice-mode", value)
    },
    on ? "on" : "off",
  )
}
