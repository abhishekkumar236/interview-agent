import type { Metadata } from "next"

import { AuthForm } from "@/features/auth/components/auth-form"

export const metadata: Metadata = { title: "Sign in" }

export default function LoginPage() {
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">Sign in</h1>
        <p className="text-sm text-muted-foreground">
          Pick up where you left off.
        </p>
      </div>
      <AuthForm mode="sign-in" />
    </div>
  )
}
