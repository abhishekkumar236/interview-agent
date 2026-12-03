import { mkdirSync, writeFileSync } from "node:fs"

import { expect, test as setup } from "@playwright/test"

import {
  AUTH_DIR,
  CREDENTIALS_FILE,
  PASSWORD,
  STATE_FILE,
  uniqueEmail,
} from "./support"

// One account for the whole run; tests reuse its cookies. The teardown deletes it.
setup("create the test user", async ({ request }) => {
  const email = uniqueEmail("e2e")
  const response = await request.post("/api/auth/register", {
    data: { email, password: PASSWORD },
  })
  expect(response.status(), await response.text()).toBe(201)

  const profile = await request.put("/api/v1/profile", {
    data: {
      full_name: "Meera Iyer",
      target_role: "Growth Marketing Lead",
      industry: "Fintech",
      years_experience: 7,
    },
  })
  expect(profile.ok()).toBe(true)

  mkdirSync(AUTH_DIR, { recursive: true })
  writeFileSync(CREDENTIALS_FILE, JSON.stringify({ email, password: PASSWORD }))
  await request.storageState({ path: STATE_FILE })
})
