import type { Metadata } from "next"

import { InterviewRoom } from "@/features/interviews/components/interview-room"

export const metadata: Metadata = { title: "Interview" }

export default async function InterviewPage({
  params,
}: PageProps<"/interviews/[id]">) {
  const { id } = await params
  return <InterviewRoom id={id} />
}
