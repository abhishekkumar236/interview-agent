import { expect, test } from "@playwright/test"

// Real stack: the API stores the document, the worker parses and embeds it (Gemini).

const JOB_DESCRIPTION = `Growth Marketing Lead at Northwind Pay, a payments startup in Bengaluru.
You will own user acquisition across paid social, search, referrals and partnerships, and build
a team of four. We need 6+ years in growth or performance marketing, strong analytics (SQL is a
plus), experience managing budgets above 2 crore rupees, and a record of lowering acquisition
cost while growing volume. Experience in regulated industries such as lending or insurance helps.`

const RESUME = `Meera Iyer, Senior Performance Marketer at Kestrel Foods, 2021 to now.
Led a team of five across paid social, search and creator partnerships. Cut customer
acquisition cost by 28 percent in one year by moving budget from television to paid social.
Built weekly cohort dashboards in SQL and Looker. Before that, growth analyst at Brightline
Travel, where referral sign-ups grew 3x after a redesign of the invite flow.`

test("paste a job description: it's processed, searchable, then deleted", async ({
  page,
}) => {
  await page.goto("/documents")
  await page.getByRole("button", { name: "Add document" }).first().click()

  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Type").click()
  await page.getByRole("option", { name: "Job description" }).click()
  await dialog.getByRole("tab", { name: "Paste text" }).click()
  await dialog.getByLabel("Text", { exact: true }).fill(JOB_DESCRIPTION)
  await dialog.getByLabel(/Title/).fill("Growth Marketing Lead – Northwind Pay")
  await dialog.getByRole("button", { name: "Add document" }).click()
  await expect(dialog).toBeHidden()

  const row = page
    .getByRole("listitem")
    .filter({ hasText: "Growth Marketing Lead – Northwind Pay" })
  await expect(row.getByText("Ready")).toBeVisible({ timeout: 30_000 })

  await row.getByRole("button", { name: /Actions for/ }).click()
  await page.getByRole("menuitem", { name: "Search" }).click()
  const sheet = page.getByRole("dialog")
  await sheet.getByLabel("Search this document").fill("analytics and SQL")
  await sheet.getByRole("button", { name: "Run search" }).click()
  await expect(sheet.getByText(/% match/).first()).toBeVisible({
    timeout: 15_000,
  })
  await page.keyboard.press("Escape")

  await row.getByRole("button", { name: /Actions for/ }).click()
  await page.getByRole("menuitem", { name: "Delete" }).click()
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Delete" })
    .click()
  await expect(row).toHaveCount(0)
})

test("upload a resume file: it's processed and shown as ready", async ({
  page,
}) => {
  await page.goto("/documents")
  await page.getByRole("button", { name: "Add document" }).first().click()

  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("File", { exact: true }).setInputFiles({
    name: "meera-iyer-resume.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(RESUME),
  })
  await dialog.getByRole("button", { name: "Add document" }).click()
  await expect(dialog).toBeHidden()

  const row = page
    .getByRole("listitem")
    .filter({ hasText: "meera-iyer-resume.txt" })
  await expect(row.getByText("Ready")).toBeVisible({ timeout: 30_000 })
  await expect(row.getByText(/Resume ·/)).toBeVisible()
})

test("a file that isn't a document is refused with a clear message", async ({
  page,
}) => {
  await page.goto("/documents")
  await page.getByRole("button", { name: "Add document" }).first().click()

  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("File", { exact: true }).setInputFiles({
    name: "photo.pdf", // the name lies; the bytes are a PNG
    mimeType: "application/pdf",
    buffer: Buffer.from([
      0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0,
    ]),
  })
  await dialog.getByRole("button", { name: "Add document" }).click()

  await expect(
    dialog.getByText("Upload a PDF, a Word (.docx) file or plain text."),
  ).toBeVisible()
})
