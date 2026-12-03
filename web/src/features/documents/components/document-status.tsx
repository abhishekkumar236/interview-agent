import { LoaderCircle } from "lucide-react"

import { Badge } from "@/components/ui/badge"

import type { DocumentItem } from "../api"

// The API's failure codes (see the backend's DocumentParser) in plain words.
const FAILURE_MESSAGES: Record<string, string> = {
  no_text_found:
    "No text found. If it's a scanned PDF, upload a text PDF or a Word file.",
  corrupt_file:
    "The file couldn't be read. Try saving it again and re-uploading.",
  encrypted_file: "The file is password-protected.",
  too_many_pages:
    "Too many pages. Resumes and job descriptions should be short.",
  text_too_long: "Too much text in this file.",
  file_missing: "The file went missing. Upload it again.",
  processing_failed:
    "Processing failed after several tries. Upload it again later.",
}

export function failureMessage(code: string | null | undefined): string {
  return (code && FAILURE_MESSAGES[code]) || "Processing failed."
}

export function DocumentStatus({ document }: { document: DocumentItem }) {
  switch (document.status) {
    case "ready":
      return (
        <Badge variant="outline" className="border-success/30 text-success">
          Ready
        </Badge>
      )
    case "failed":
      return (
        <Badge
          variant="outline"
          className="border-destructive/30 text-destructive"
        >
          Failed
        </Badge>
      )
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground">
          <LoaderCircle className="animate-spin" aria-hidden />
          Processing
        </Badge>
      )
  }
}
