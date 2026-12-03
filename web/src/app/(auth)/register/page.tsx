import type { Metadata } from "next"

import { AuthForm } from "@/features/auth/components/auth-form"

export const metadata: Metadata = { title: "Create account" }

export default function RegisterPage() {
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">
          Create your account
        </h1>
        <p className="text-sm text-muted-foreground">
          Practise interviews for any role: sales, design, engineering,
          marketing.
        </p>
      </div>
      <AuthForm mode="register" />
    </div>
  )
}
