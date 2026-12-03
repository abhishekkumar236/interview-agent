import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { DashboardView } from "@/features/dashboard/dashboard-view"

export const metadata: Metadata = { title: "Dashboard" }

export default function DashboardPage() {
  return (
    <>
      <PageHeader title="Dashboard" description="Your practice at a glance." />
      <DashboardView />
    </>
  )
}
