import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
} from "@tanstack/react-query"

import { api, send, unwrap, type Schemas } from "@/lib/api/client"

export type DocumentItem = Schemas["DocumentResponse"]
export type DocumentKind = DocumentItem["kind"]
export type DocumentStatus = DocumentItem["status"]

const PAGE_SIZE = 20
const POLL_MS = 2_000

export const documentKeys = {
  all: ["documents"] as const,
  list: (kind: DocumentKind | "all") => ["documents", "list", kind] as const,
  search: (id: string, query: string) =>
    ["documents", "search", id, query] as const,
}

export const KIND_LABELS: Record<DocumentKind, string> = {
  resume: "Resume",
  job_description: "Job description",
}

export function isProcessing(status: DocumentStatus): boolean {
  return status === "pending" || status === "processing"
}

/**
 * The user's documents, newest first, a page at a time. While any of them is still
 * being processed by the worker, the list refreshes every 2 seconds.
 */
export function useDocuments(kind: DocumentKind | "all" = "all") {
  return useInfiniteQuery({
    queryKey: documentKeys.list(kind),
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET("/v1/documents", {
          params: {
            query: {
              limit: PAGE_SIZE,
              offset: pageParam,
              ...(kind === "all" ? {} : { kind }),
            },
          },
        }),
      ),
    getNextPageParam: (last) =>
      last.has_more ? last.offset + last.limit : undefined,
    refetchInterval: (query) =>
      query.state.data?.pages.some((page) =>
        page.items.some((d) => isProcessing(d.status)),
      )
        ? POLL_MS
        : false,
    placeholderData: keepPreviousData,
  })
}

/** Ready documents of one kind, for pickers (the first 100 is plenty for a picker). */
export function useReadyDocuments(kind: DocumentKind) {
  return useQuery({
    queryKey: [...documentKeys.list(kind), "ready"],
    queryFn: () =>
      unwrap(
        api.GET("/v1/documents", { params: { query: { kind, limit: 100 } } }),
      ),
    select: (page) =>
      page.items.filter((document) => document.status === "ready"),
  })
}

export type UploadInput =
  | { source: "file"; kind: DocumentKind; file: File; title?: string }
  | { source: "text"; kind: DocumentKind; text: string; title: string }

export function useUploadDocument() {
  return useMutation({
    mutationFn: async (input: UploadInput): Promise<DocumentItem> => {
      if (input.source === "text") {
        return unwrap(
          api.POST("/v1/documents/text", {
            body: { kind: input.kind, title: input.title, text: input.text },
          }),
        )
      }
      const form = new FormData()
      form.set("kind", input.kind)
      form.set("file", input.file)
      if (input.title) form.set("title", input.title)
      const response = await send("/api/v1/documents", {
        method: "POST",
        body: form,
      })
      return (await response.json()) as DocumentItem
    },
    onSuccess: (_document, _input, _result, context) =>
      context.client.invalidateQueries({ queryKey: documentKeys.all }),
  })
}

export function useDeleteDocument() {
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.DELETE("/v1/documents/{document_id}", {
          params: { path: { document_id: id } },
        }),
      ),
    onSuccess: (_data, _id, _result, context) =>
      context.client.invalidateQueries({ queryKey: documentKeys.all }),
  })
}

export function useDocumentSearch(id: string, query: string) {
  return useQuery({
    queryKey: documentKeys.search(id, query),
    queryFn: () =>
      unwrap(
        api.GET("/v1/documents/{document_id}/search", {
          params: { path: { document_id: id }, query: { q: query, limit: 5 } },
        }),
      ),
    enabled: query.trim().length > 0,
    staleTime: 5 * 60_000,
  })
}
