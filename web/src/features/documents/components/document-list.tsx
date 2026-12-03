"use client"

import { FileText, MoreHorizontal, Search, Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { ErrorState } from "@/components/error-state"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { errorMessage } from "@/lib/api/errors"
import { formatBytes, formatDateTime } from "@/lib/format"

import {
  KIND_LABELS,
  useDeleteDocument,
  useDocuments,
  type DocumentItem,
  type DocumentKind,
} from "../api"
import { DocumentStatus, failureMessage } from "./document-status"
import { SearchSheet } from "./search-sheet"
import { UploadDialog } from "./upload-dialog"

export function DocumentList({ kind }: { kind: DocumentKind | "all" }) {
  const query = useDocuments(kind)
  const [searching, setSearching] = useState<DocumentItem | null>(null)
  const [deleting, setDeleting] = useState<DocumentItem | null>(null)

  if (query.isPending) return <ListSkeleton />
  if (query.isError)
    return <ErrorState error={query.error} onRetry={() => query.refetch()} />

  const items = query.data.pages.flatMap((page) => page.items)
  if (items.length === 0) return <NoDocuments kind={kind} />

  return (
    <>
      <Card className="divide-y py-0">
        <ul className="divide-y">
          {items.map((document) => (
            <li key={document.id} className="flex items-start gap-3 p-4">
              <span className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground">
                <FileText className="size-4" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <p className="min-w-0 truncate font-medium">
                    {document.title}
                  </p>
                  <DocumentStatus document={document} />
                </div>
                <p className="numeric mt-1 truncate text-xs text-muted-foreground">
                  {KIND_LABELS[document.kind]} ·{" "}
                  {formatBytes(document.size_bytes)}
                  {document.chunk_count
                    ? ` · ${document.chunk_count} passages`
                    : ""}{" "}
                  · {formatDateTime(document.created_at)}
                </p>
                {document.status === "failed" ? (
                  <p className="mt-1.5 text-sm text-destructive">
                    {failureMessage(document.failure_code)}
                  </p>
                ) : null}
              </div>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Actions for ${document.title}`}
                  >
                    <MoreHorizontal aria-hidden />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem
                    disabled={document.status !== "ready"}
                    onSelect={() => setSearching(document)}
                  >
                    <Search aria-hidden /> Search
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    variant="destructive"
                    onSelect={() => setDeleting(document)}
                  >
                    <Trash2 aria-hidden /> Delete
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
          ))}
        </ul>
      </Card>

      {query.hasNextPage ? (
        <div className="mt-3 flex justify-center">
          <Button
            variant="outline"
            onClick={() => query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
          >
            {query.isFetchingNextPage ? "Loading…" : "Load more"}
          </Button>
        </div>
      ) : null}

      <SearchSheet
        document={searching}
        onOpenChange={(open) => !open && setSearching(null)}
      />
      <DeleteDocumentDialog
        document={deleting}
        onClose={() => setDeleting(null)}
      />
    </>
  )
}

function DeleteDocumentDialog({
  document,
  onClose,
}: {
  document: DocumentItem | null
  onClose: () => void
}) {
  const remove = useDeleteDocument()
  return (
    <AlertDialog
      open={document !== null}
      onOpenChange={(open) => !open && onClose()}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete this document?</AlertDialogTitle>
          <AlertDialogDescription>
            “{document?.title}” and everything taken from it will be deleted.
            Interviews that used it keep their questions and feedback.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            disabled={remove.isPending}
            onClick={(event) => {
              event.preventDefault()
              if (!document) return
              remove.mutate(document.id, {
                onSuccess: () => {
                  toast.success("Document deleted.")
                  onClose()
                },
                onError: (error) => toast.error(errorMessage(error)),
              })
            }}
          >
            {remove.isPending ? "Deleting…" : "Delete"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

function NoDocuments({ kind }: { kind: DocumentKind | "all" }) {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <FileText aria-hidden />
        </EmptyMedia>
        <EmptyTitle>
          {kind === "job_description"
            ? "No job descriptions yet"
            : kind === "resume"
              ? "No resumes yet"
              : "No documents yet"}
        </EmptyTitle>
        <EmptyDescription>
          Add your resume and the job description you&apos;re preparing for. The
          interviewer builds its questions from both.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <UploadDialog defaultKind={kind === "all" ? "resume" : kind} />
      </EmptyContent>
    </Empty>
  )
}

function ListSkeleton() {
  return (
    <div className="space-y-2" aria-busy="true" aria-label="Loading documents">
      {Array.from({ length: 3 }, (_, i) => (
        <Skeleton key={i} className="h-16 w-full" />
      ))}
    </div>
  )
}
