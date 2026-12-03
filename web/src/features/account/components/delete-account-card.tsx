"use client"

import { useQueryClient } from "@tanstack/react-query"
import { useRouter } from "next/navigation"
import { useState, type FormEvent } from "react"

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Field, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { signOut } from "@/features/auth/api"
import { errorMessage } from "@/lib/api/errors"

import { useDeleteAccount } from "../api"

export function DeleteAccountCard() {
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState("")
  const [problem, setProblem] = useState<string | null>(null)
  const remove = useDeleteAccount()
  const queryClient = useQueryClient()
  const router = useRouter()

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!password) return setProblem("Enter your password.")
    remove.mutate(password, {
      onSuccess: async () => {
        await signOut().catch(() => undefined) // the account is gone; this just clears cookies
        queryClient.clear()
        router.replace("/login")
      },
      onError: (error) => setProblem(errorMessage(error)),
    })
  }

  return (
    <Card className="border-destructive/30">
      <CardHeader>
        <CardTitle>Delete account</CardTitle>
        <CardDescription>
          Erases your profile, documents, files and interviews. This can&apos;t
          be undone.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <AlertDialog
          open={open}
          onOpenChange={(next) => {
            setOpen(next)
            if (!next) {
              setPassword("")
              setProblem(null)
            }
          }}
        >
          <AlertDialogTrigger asChild>
            <Button variant="destructive">Delete my account</Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <form onSubmit={submit} noValidate className="grid gap-4">
              <AlertDialogHeader>
                <AlertDialogTitle>Delete your account?</AlertDialogTitle>
                <AlertDialogDescription>
                  Everything is erased for good. Enter your password to confirm.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <Field data-invalid={Boolean(problem)}>
                <FieldLabel htmlFor="confirm-password">Password</FieldLabel>
                <Input
                  id="confirm-password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  aria-invalid={Boolean(problem)}
                />
                {problem ? <FieldError>{problem}</FieldError> : null}
              </Field>
              <AlertDialogFooter>
                <AlertDialogCancel type="button">Cancel</AlertDialogCancel>
                <Button
                  type="submit"
                  variant="destructive"
                  disabled={remove.isPending}
                >
                  {remove.isPending ? "Deleting…" : "Delete everything"}
                </Button>
              </AlertDialogFooter>
            </form>
          </AlertDialogContent>
        </AlertDialog>
      </CardContent>
    </Card>
  )
}
