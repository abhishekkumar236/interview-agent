import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { DeleteAccountCard } from "@/features/account/components/delete-account-card"
import { ProfileCard } from "@/features/account/components/profile-form"

export const metadata: Metadata = { title: "Settings" }

export default function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" description="Your profile and account." />
      <div className="max-w-3xl space-y-6">
        <ProfileCard />
        <DeleteAccountCard />
      </div>
    </>
  )
}
