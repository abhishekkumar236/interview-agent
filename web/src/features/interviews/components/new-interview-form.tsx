"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { ArrowRight, FileText } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { Controller, useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { ErrorState } from "@/components/error-state"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { useReadyDocuments } from "@/features/documents/api"
import { errorMessage } from "@/lib/api/errors"
import { formatDate } from "@/lib/format"

import { FOCUS_LABELS, useCreateInterview, type Focus } from "../api"

const QUESTION_COUNTS = [3, 5, 7, 10] as const
const FOCUS_HINTS: Record<Focus, string> = {
  mixed: "Past experience and job skills, about half each",
  behavioral: "“Tell me about a time…” questions about your experience",
  role_specific: "The skills and knowledge this job asks for",
}

const schema = z.object({
  resume_id: z.string().min(1, "Choose a resume"),
  job_description_id: z.string().min(1, "Choose a job description"),
  question_count: z.number().int().min(3).max(10),
  focus: z.enum(["mixed", "behavioral", "role_specific"]),
})
type Values = z.infer<typeof schema>

export function NewInterviewForm() {
  const resumes = useReadyDocuments("resume")
  const jobs = useReadyDocuments("job_description")

  if (resumes.isPending || jobs.isPending) {
    return <Skeleton className="h-96 w-full max-w-2xl" />
  }
  if (resumes.isError || jobs.isError) {
    return (
      <ErrorState
        error={resumes.error ?? jobs.error}
        onRetry={() => {
          void resumes.refetch()
          void jobs.refetch()
        }}
      />
    )
  }
  if (resumes.data.length === 0 || jobs.data.length === 0) {
    return <MissingDocuments needsResume={resumes.data.length === 0} />
  }
  return <InterviewForm resumes={resumes.data} jobs={jobs.data} />
}

type Option = { id: string; title: string; created_at: string }

function InterviewForm({
  resumes,
  jobs,
}: {
  resumes: Option[]
  jobs: Option[]
}) {
  const router = useRouter()
  const create = useCreateInterview()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      resume_id: resumes[0].id, // newest first
      job_description_id: jobs[0].id,
      question_count: 5,
      focus: "mixed",
    },
  })

  const onSubmit = form.handleSubmit((values) =>
    create.mutate(values, {
      onSuccess: (interview) => router.push(`/interviews/${interview.id}`),
      onError: (error) => toast.error(errorMessage(error)),
    }),
  )

  return (
    <Card className="max-w-2xl">
      <CardContent>
        <form onSubmit={onSubmit} noValidate>
          <FieldGroup>
            <DocumentSelect
              name="resume_id"
              label="Resume"
              options={resumes}
              control={form.control}
            />
            <DocumentSelect
              name="job_description_id"
              label="Job description"
              options={jobs}
              control={form.control}
            />

            <Controller
              name="question_count"
              control={form.control}
              render={({ field }) => (
                <FieldSet>
                  <FieldLegend variant="label">Questions</FieldLegend>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    value={String(field.value)}
                    onValueChange={(value) =>
                      value && field.onChange(Number(value))
                    }
                    className="w-full sm:w-auto"
                  >
                    {QUESTION_COUNTS.map((count) => (
                      <ToggleGroupItem
                        key={count}
                        value={String(count)}
                        className="numeric flex-1 sm:w-14 sm:flex-none"
                      >
                        {count}
                      </ToggleGroupItem>
                    ))}
                  </ToggleGroup>
                  <FieldDescription>
                    About 2 minutes per question.
                  </FieldDescription>
                </FieldSet>
              )}
            />

            <Controller
              name="focus"
              control={form.control}
              render={({ field }) => (
                <FieldSet>
                  <FieldLegend variant="label">Focus</FieldLegend>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    value={field.value}
                    onValueChange={(value) => value && field.onChange(value)}
                    className="w-full flex-wrap sm:w-auto"
                  >
                    {(Object.keys(FOCUS_LABELS) as Focus[]).map((focus) => (
                      <ToggleGroupItem
                        key={focus}
                        value={focus}
                        className="flex-1 sm:flex-none"
                      >
                        {FOCUS_LABELS[focus]}
                      </ToggleGroupItem>
                    ))}
                  </ToggleGroup>
                  <FieldDescription>
                    {FOCUS_HINTS[field.value]}
                  </FieldDescription>
                </FieldSet>
              )}
            />

            <Field orientation="horizontal" className="justify-end">
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? "Starting…" : "Start interview"}
                <ArrowRight aria-hidden />
              </Button>
            </Field>
          </FieldGroup>
        </form>
      </CardContent>
    </Card>
  )
}

function DocumentSelect({
  name,
  label,
  options,
  control,
}: {
  name: "resume_id" | "job_description_id"
  label: string
  options: Option[]
  control: ReturnType<typeof useForm<Values>>["control"]
}) {
  return (
    <Controller
      name={name}
      control={control}
      render={({ field, fieldState }) => (
        <Field data-invalid={fieldState.invalid}>
          <FieldLabel htmlFor={name}>{label}</FieldLabel>
          <Select value={field.value} onValueChange={field.onChange}>
            <SelectTrigger
              id={name}
              className="w-full"
              aria-invalid={fieldState.invalid}
            >
              <SelectValue placeholder={`Choose a ${label.toLowerCase()}`} />
            </SelectTrigger>
            <SelectContent>
              {options.map((option) => (
                <SelectItem key={option.id} value={option.id}>
                  <span className="truncate">{option.title}</span>
                  <span className="numeric ml-2 text-xs text-muted-foreground">
                    {formatDate(option.created_at)}
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <FieldError errors={[fieldState.error]} />
        </Field>
      )}
    />
  )
}

function MissingDocuments({ needsResume }: { needsResume: boolean }) {
  return (
    <Empty className="max-w-2xl border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <FileText aria-hidden />
        </EmptyMedia>
        <EmptyTitle>
          {needsResume
            ? "Add your resume first"
            : "Add a job description first"}
        </EmptyTitle>
        <EmptyDescription>
          The interviewer plans its questions from your resume and the job
          you&apos;re applying for. Both need to be uploaded and processed.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button asChild>
          <Link href="/documents">Go to documents</Link>
        </Button>
      </EmptyContent>
    </Empty>
  )
}
