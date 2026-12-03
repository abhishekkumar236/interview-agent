"use client"

import { Upload } from "lucide-react"
import { useState, type FormEvent } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { ApiError, errorMessage } from "@/lib/api/errors"
import { formatBytes } from "@/lib/format"

import { KIND_LABELS, useUploadDocument, type DocumentKind } from "../api"

const MAX_BYTES = 5 * 1024 * 1024 // the API's DOCUMENT_MAX_BYTES default
const ACCEPT =
  ".pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"

export function UploadDialog({
  defaultKind = "resume",
}: {
  defaultKind?: DocumentKind
}) {
  const [open, setOpen] = useState(false)
  const [source, setSource] = useState<"file" | "text">("file")
  const [kind, setKind] = useState<DocumentKind>(defaultKind)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState("")
  const [text, setText] = useState("")
  const [problem, setProblem] = useState<string | null>(null)
  const upload = useUploadDocument()

  function reset() {
    setSource("file")
    setKind(defaultKind)
    setFile(null)
    setTitle("")
    setText("")
    setProblem(null)
  }

  function check(): string | null {
    if (source === "file") {
      if (!file) return "Choose a file."
      if (file.size === 0) return "That file is empty."
      if (file.size > MAX_BYTES)
        return `That file is ${formatBytes(file.size)}; the limit is 5 MB.`
      return null
    }
    if (!title.trim()) return "Give it a title, e.g. the job and company."
    if (!text.trim()) return "Paste the text."
    return null
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const issue = check()
    setProblem(issue)
    if (issue) return
    const input =
      source === "file" && file
        ? {
            source: "file" as const,
            kind,
            file,
            title: title.trim() || undefined,
          }
        : {
            source: "text" as const,
            kind,
            text: text.trim(),
            title: title.trim(),
          }
    upload.mutate(input, {
      onSuccess: () => {
        toast.success("Uploaded. Processing takes a few seconds.")
        setOpen(false)
        reset()
      },
      onError: (error) =>
        setProblem(
          error instanceof ApiError && error.code === "unsupported_file_type"
            ? "Upload a PDF, a Word (.docx) file or plain text."
            : errorMessage(error),
        ),
    })
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (!next) reset()
      }}
    >
      <DialogTrigger asChild>
        <Button>
          <Upload aria-hidden /> Add document
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={submit} noValidate>
          <DialogHeader>
            <DialogTitle>Add a document</DialogTitle>
            <DialogDescription>
              Your resume, or the description of a job you&apos;re applying for.
            </DialogDescription>
          </DialogHeader>

          <FieldGroup className="py-5">
            <Field>
              <FieldLabel htmlFor="kind">Type</FieldLabel>
              <Select
                value={kind}
                onValueChange={(value) => setKind(value as DocumentKind)}
              >
                <SelectTrigger id="kind" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(Object.keys(KIND_LABELS) as DocumentKind[]).map(
                    (option) => (
                      <SelectItem key={option} value={option}>
                        {KIND_LABELS[option]}
                      </SelectItem>
                    ),
                  )}
                </SelectContent>
              </Select>
            </Field>

            <Tabs
              value={source}
              onValueChange={(value) => setSource(value as "file" | "text")}
            >
              <TabsList className="w-full">
                <TabsTrigger value="file">Upload a file</TabsTrigger>
                <TabsTrigger value="text">Paste text</TabsTrigger>
              </TabsList>
              <TabsContent value="file" className="pt-3">
                <Field>
                  <FieldLabel htmlFor="file">File</FieldLabel>
                  <Input
                    id="file"
                    type="file"
                    accept={ACCEPT}
                    onChange={(event) =>
                      setFile(event.target.files?.[0] ?? null)
                    }
                  />
                  <FieldDescription>
                    PDF, Word (.docx) or text, up to 5 MB.
                  </FieldDescription>
                </Field>
              </TabsContent>
              <TabsContent value="text" className="pt-3">
                <Field>
                  <FieldLabel htmlFor="text">Text</FieldLabel>
                  <Textarea
                    id="text"
                    value={text}
                    onChange={(event) => setText(event.target.value)}
                    className="max-h-64 min-h-32"
                    placeholder="Paste the job description here…"
                  />
                </Field>
              </TabsContent>
            </Tabs>

            <Field>
              <FieldLabel htmlFor="title">
                Title{" "}
                {source === "file" ? (
                  <span className="text-muted-foreground">(optional)</span>
                ) : null}
              </FieldLabel>
              <Input
                id="title"
                value={title}
                maxLength={200}
                onChange={(event) => setTitle(event.target.value)}
                placeholder={
                  kind === "resume"
                    ? "Resume – 2026"
                    : "Growth Lead at Northwind"
                }
              />
            </Field>
            {problem ? <FieldError>{problem}</FieldError> : null}
          </FieldGroup>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={upload.isPending}>
              {upload.isPending ? "Uploading…" : "Add document"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
