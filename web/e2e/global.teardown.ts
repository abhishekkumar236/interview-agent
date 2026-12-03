import { readFileSync } from "node:fs"

import { expect, test as teardown } from "@playwright/test"

import { CREDENTIALS_FILE, STATE_FILE } from "./support"

teardown.use({ storageState: STATE_FILE })

// Deletes the test user and everything it made (documents, files, interviews).
teardown("delete the test user", async ({ request }) => {
  const { password } = JSON.parse(readFileSync(CREDENTIALS_FILE, "utf8")) as {
    password: string
  }
  const response = await request.delete("/api/v1/me", { data: { password } })
  expect(response.status()).toBe(204)
})
