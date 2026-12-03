"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { ErrorState } from "@/components/error-state"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { errorMessage } from "@/lib/api/errors"

import { useProfile, useSaveProfile, type Profile } from "../api"

// The same limits as the API's ProfileRequest.
const schema = z.object({
  full_name: z.string().trim().min(1, "Enter your name").max(100),
  target_role: z
    .string()
    .trim()
    .min(1, "Enter the role you're preparing for")
    .max(100),
  industry: z.string().trim().max(100),
  years_experience: z
    .string()
    .trim()
    .refine(
      (value) => value === "" || /^\d+$/.test(value),
      "Whole years, e.g. 4",
    )
    .refine((value) => value === "" || Number(value) <= 60, "At most 60"),
})
type Values = z.infer<typeof schema>

export function ProfileCard() {
  const profile = useProfile()
  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile</CardTitle>
        <CardDescription>
          The interviewer pitches its questions at this role and level.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {profile.isPending ? (
          <Skeleton className="h-64 w-full" />
        ) : profile.isError ? (
          <ErrorState error={profile.error} onRetry={() => profile.refetch()} />
        ) : (
          <ProfileForm profile={profile.data} />
        )}
      </CardContent>
    </Card>
  )
}

function ProfileForm({ profile }: { profile: Profile | null }) {
  const save = useSaveProfile()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      full_name: profile?.full_name ?? "",
      target_role: profile?.target_role ?? "",
      industry: profile?.industry ?? "",
      years_experience: profile?.years_experience?.toString() ?? "",
    },
  })
  const { errors, isDirty } = form.formState

  const onSubmit = form.handleSubmit((values) =>
    save.mutate(
      {
        full_name: values.full_name,
        target_role: values.target_role,
        industry: values.industry || null,
        years_experience:
          values.years_experience === ""
            ? null
            : Number(values.years_experience),
      },
      {
        onSuccess: (saved) => {
          toast.success("Profile saved.")
          form.reset({
            full_name: saved.full_name,
            target_role: saved.target_role,
            industry: saved.industry ?? "",
            years_experience: saved.years_experience?.toString() ?? "",
          })
        },
        onError: (error) => toast.error(errorMessage(error)),
      },
    ),
  )

  return (
    <form onSubmit={onSubmit} noValidate>
      <FieldGroup>
        <div className="grid gap-5 sm:grid-cols-2">
          <TextField
            label="Full name"
            name="full_name"
            error={errors.full_name?.message}
            form={form}
            autoComplete="name"
          />
          <TextField
            label="Target role"
            name="target_role"
            error={errors.target_role?.message}
            form={form}
            placeholder="Growth Marketing Lead"
          />
          <TextField
            label="Industry"
            name="industry"
            error={errors.industry?.message}
            form={form}
            placeholder="Fintech"
            optional
          />
          <TextField
            label="Years of experience"
            name="years_experience"
            error={errors.years_experience?.message}
            form={form}
            inputMode="numeric"
            optional
          />
        </div>
        <div className="flex justify-end">
          <Button type="submit" disabled={save.isPending || !isDirty}>
            {save.isPending ? "Saving…" : "Save profile"}
          </Button>
        </div>
      </FieldGroup>
    </form>
  )
}

function TextField({
  label,
  name,
  error,
  form,
  optional = false,
  ...input
}: {
  label: string
  name: keyof Values
  error?: string
  form: ReturnType<typeof useForm<Values>>
  optional?: boolean
} & Omit<React.ComponentProps<"input">, "name" | "form">) {
  return (
    <Field data-invalid={Boolean(error)}>
      <FieldLabel htmlFor={name}>
        {label}
        {optional ? (
          <span className="font-normal text-muted-foreground"> (optional)</span>
        ) : null}
      </FieldLabel>
      <Input
        id={name}
        aria-invalid={Boolean(error)}
        {...input}
        {...form.register(name)}
      />
      {error ? <FieldError>{error}</FieldError> : null}
      {name === "years_experience" && !error ? (
        <FieldDescription>Helps set the difficulty.</FieldDescription>
      ) : null}
    </Field>
  )
}
