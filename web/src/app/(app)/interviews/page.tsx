import { Plus } from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"

import { PageHeader } from "@/components/page-header"
import { Button } from "@/components/ui/button"
import { InterviewList } from "@/features/interviews/components/interview-list"

export const metadata: Metadata = { title: "Interviews" }

export default function InterviewsPage() {
  return (
    <>
      <PageHeader
        title="Interviews"
        description="Every practice session, with its score."
        actions={
          <Button asChild>
            <Link href="/interviews/new">
              <Plus aria-hidden /> New interview
            </Link>
          </Button>
        }
      />
      <InterviewList />
    </>
  )
}
