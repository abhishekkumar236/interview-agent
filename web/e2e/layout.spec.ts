import { expect, test } from "@playwright/test"

import { FakeInterviewServer, INTERVIEW_ID } from "./fake-interview"
import {
  expectInternalLinksWork,
  expectNoHorizontalOverflow,
  VIEWPORTS,
} from "./support"

const APP_PAGES = [
  "/dashboard",
  "/interviews",
  "/interviews/new",
  "/documents",
  "/settings",
]
const PUBLIC_PAGES = ["/login", "/register", "/this-page-does-not-exist"]

for (const [name, viewport] of Object.entries(VIEWPORTS)) {
  test.describe(`${name} (${viewport.width}px)`, () => {
    test.use({ viewport })

    test("app pages fit the screen", async ({ page }) => {
      for (const path of APP_PAGES) {
        await page.goto(path)
        await expect(page.locator("main h1")).toBeVisible()
        await page.waitForLoadState("networkidle")
        await test.step(path, () => expectNoHorizontalOverflow(page))
      }
    })

    test("the interview room fits the screen, long text included", async ({
      page,
    }) => {
      await new FakeInterviewServer(3).complete().install(page)
      await page.goto(`/interviews/${INTERVIEW_ID}`)
      await expect(page.getByText("Interview summary")).toBeVisible()
      await expectNoHorizontalOverflow(page)
    })

    test.describe("signed out", () => {
      test.use({ storageState: { cookies: [], origins: [] } })

      test("public pages fit the screen", async ({ page }) => {
        for (const path of PUBLIC_PAGES) {
          await page.goto(path)
          await expect(page.locator("h1").first()).toBeVisible()
          await test.step(path, () => expectNoHorizontalOverflow(page))
        }
      })
    })
  })
}

test.describe("phone menu", () => {
  test.use({ viewport: VIEWPORTS.phone })

  test("opens, navigates, and closes", async ({ page }) => {
    await page.goto("/dashboard")
    await page.getByRole("button", { name: "Open menu" }).click()
    const menu = page.getByRole("dialog")
    await menu.getByRole("link", { name: "Documents" }).click()
    await expect(page).toHaveURL(/\/documents$/)
    await expect(menu).toBeHidden()
    await expectNoHorizontalOverflow(page)
  })
})

test("every internal link on every page leads somewhere", async ({ page }) => {
  for (const path of APP_PAGES) {
    await page.goto(path)
    await expect(page.locator("main h1")).toBeVisible()
    await test.step(path, () => expectInternalLinksWork(page))
  }
})

test("an unknown page shows the 404 page with a way back", async ({ page }) => {
  const response = await page.goto("/no-such-page")
  expect(response?.status()).toBe(404)
  await expect(
    page.getByRole("heading", { name: "Page not found" }),
  ).toBeVisible()
  await page.getByRole("link", { name: "Go to the dashboard" }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
})
