"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { ApiError, errorMessage } from "@/lib/api/errors"
import { safeNextPath } from "@/lib/session-cookies"

import { register as registerAccount, signIn } from "../api"

const PASSWORD_MIN = 12 // the API's rule (NIST: length beats complexity)

const signInSchema = z.object({
  email: z.email("Enter a valid email address"),
  password: z.string().min(1, "Enter your password"),
})
const registerSchema = z.object({
  email: z.email("Enter a valid email address"),
  password: z
    .string()
    .min(PASSWORD_MIN, `Use at least ${PASSWORD_MIN} characters`)
    .max(128, "Use at most 128 characters"),
})
type Values = z.infer<typeof signInSchema>

export function AuthForm({ mode }: { mode: "sign-in" | "register" }) {
  const router = useRouter()
  const [problem, setProblem] = useState<string | null>(null)
  const form = useForm<Values>({
    resolver: zodResolver(mode === "register" ? registerSchema : signInSchema),
    defaultValues: { email: "", password: "" },
  })
  const { errors, isSubmitting } = form.formState

  const onSubmit = form.handleSubmit(async (values) => {
    setProblem(null)
    try {
      await (mode === "register" ? registerAccount(values) : signIn(values))
      // Read at submit time, not during render, so the page itself stays static.
      const next = new URLSearchParams(window.location.search).get("next")
      router.replace(safeNextPath(next))
      router.refresh()
    } catch (error) {
      // Field-level problems from the API (422) go next to their fields.
      if (error instanceof ApiError && error.fieldErrors.length > 0) {
        for (const { field, message } of error.fieldErrors) {
          if (field === "email" || field === "password")
            form.setError(field, { message })
        }
        return
      }
      setProblem(errorMessage(error))
    }
  })

  return (
    <form onSubmit={onSubmit} noValidate>
      <FieldGroup>
        {problem ? (
          <Alert variant="destructive">
            <AlertDescription>{problem}</AlertDescription>
          </Alert>
        ) : null}
        <Field data-invalid={Boolean(errors.email)}>
          <FieldLabel htmlFor="email">Email</FieldLabel>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            autoFocus
            aria-invalid={Boolean(errors.email)}
            {...form.register("email")}
          />
          <FieldError errors={[errors.email]} />
        </Field>
        <Field data-invalid={Boolean(errors.password)}>
          <FieldLabel htmlFor="password">Password</FieldLabel>
          <Input
            id="password"
            type="password"
            autoComplete={
              mode === "register" ? "new-password" : "current-password"
            }
            aria-invalid={Boolean(errors.password)}
            {...form.register("password")}
          />
          {mode === "register" ? (
            <FieldDescription>
              At least {PASSWORD_MIN} characters. A short sentence works well.
            </FieldDescription>
          ) : null}
          <FieldError errors={[errors.password]} />
        </Field>
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting
            ? mode === "register"
              ? "Creating account…"
              : "Signing in…"
            : mode === "register"
              ? "Create account"
              : "Sign in"}
        </Button>
        <p className="text-center text-sm text-muted-foreground">
          {mode === "register" ? "Already have an account? " : "New here? "}
          <Link
            href={mode === "register" ? "/login" : "/register"}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            {mode === "register" ? "Sign in" : "Create an account"}
          </Link>
        </p>
      </FieldGroup>
    </form>
  )
}
