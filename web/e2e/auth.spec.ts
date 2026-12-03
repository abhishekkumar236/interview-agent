import { expect, test } from "@playwright/test"

import { CREDENTIALS_FILE, PASSWORD, uniqueEmail } from "./support"
import { readFileSync } from "node:fs"

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("app pages send you to sign in, and back after", async ({ page }) => {
    const { email } = JSON.parse(readFileSync(CREDENTIALS_FILE, "utf8")) as {
      email: string
    }

    await page.goto("/documents")
    await expect(page).toHaveURL(/\/login\?next=%2Fdocuments$/)

    await page.getByLabel("Email").fill(email)
    await page.getByLabel("Password").fill(PASSWORD)
    await page.getByRole("button", { name: "Sign in" }).click()

    await expect(page).toHaveURL(/\/documents$/)
    await expect(page.getByRole("heading", { name: "Documents" })).toBeVisible()
  })

  test("a wrong password shows the API's message and keeps you on the page", async ({
    page,
  }) => {
    const { email } = JSON.parse(readFileSync(CREDENTIALS_FILE, "utf8")) as {
      email: string
    }
    await page.goto("/login")

    await page.getByLabel("Email").fill(email)
    await page.getByLabel("Password").fill("not my password")
    await page.getByRole("button", { name: "Sign in" }).click()

    await expect(
      page.getByText("Email or password is incorrect."),
    ).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
  })

  test("the form checks the password length before sending", async ({
    page,
  }) => {
    await page.goto("/register")

    await page.getByLabel("Email").fill(uniqueEmail("short"))
    await page.getByLabel("Password").fill("too short")
    await page.getByRole("button", { name: "Create account" }).click()

    await expect(page.getByText("Use at least 12 characters")).toBeVisible()
  })

  test("register, land on the dashboard, sign out", async ({ page }) => {
    const email = uniqueEmail("signup")
    await page.goto("/register")
    await page.getByLabel("Email").fill(email)
    await page.getByLabel("Password").fill(PASSWORD)
    await page.getByRole("button", { name: "Create account" }).click()

    await expect(page).toHaveURL(/\/dashboard$/)
    await expect(page.getByText("Get ready in four steps")).toBeVisible()

    await page.getByRole("button", { name: /signup-/ }).click()
    await page.getByRole("menuitem", { name: "Sign out" }).click()
    await expect(page).toHaveURL(/\/login$/)

    // Signed out for real: the session cookie is gone, so app pages redirect again.
    await page.goto("/dashboard")
    await expect(page).toHaveURL(/\/login\?next=/)

    // Clean up: sign back in and delete this extra account.
    await page.request.post("/api/auth/login", {
      data: { email, password: PASSWORD },
    })
    const deleted = await page.request.delete("/api/v1/me", {
      data: { password: PASSWORD },
    })
    expect(deleted.status()).toBe(204)
  })
})
