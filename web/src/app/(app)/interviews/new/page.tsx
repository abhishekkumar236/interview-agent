import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { NewInterviewForm } from "@/features/interviews/components/new-interview-form"

export const metadata: Metadata = { title: "New interview" }

export default function NewInterviewPage() {
  return (
    <>
      <PageHeader
        title="New interview"
        description="The interviewer plans its questions from these two documents."
      />
      <NewInterviewForm />
    </>
  )
}
