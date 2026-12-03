import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
} from "@tanstack/react-query"

import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Interview = Schemas["InterviewResponse"]
export type InterviewListItem = Schemas["InterviewListItem"]
export type InterviewInput = Schemas["CreateInterviewRequest"]
export type Turn = Schemas["TurnResponse"]
export type Evaluation = Schemas["Evaluation"]
export type Focus = NonNullable<InterviewInput["focus"]>

const PAGE_SIZE = 20

export const interviewKeys = {
  all: ["interviews"] as const,
  list: ["interviews", "list"] as const,
  detail: (id: string) => ["interviews", "detail", id] as const,
}

export const FOCUS_LABELS: Record<Focus, string> = {
  mixed: "Mixed",
  behavioral: "Behavioral",
  role_specific: "Role-specific",
}

export const STATUS_LABELS: Record<Interview["status"], string> = {
  ready_for_question: "In progress",
  awaiting_answer: "Your turn",
  ready_for_summary: "Wrapping up",
  completed: "Completed",
}

export function useInterviews() {
  return useInfiniteQuery({
    queryKey: interviewKeys.list,
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      unwrap(
        api.GET("/v1/interviews", {
          params: { query: { limit: PAGE_SIZE, offset: pageParam } },
        }),
      ),
    getNextPageParam: (last) =>
      last.has_more ? last.offset + last.limit : undefined,
    placeholderData: keepPreviousData,
  })
}

export function useInterview(id: string) {
  return useQuery({
    queryKey: interviewKeys.detail(id),
    queryFn: () =>
      unwrap(
        api.GET("/v1/interviews/{interview_id}", {
          params: { path: { interview_id: id } },
        }),
      ),
  })
}

export function useCreateInterview() {
  return useMutation({
    mutationFn: (input: InterviewInput) =>
      unwrap(api.POST("/v1/interviews", { body: input })),
    onSuccess: (interview, _input, _result, context) => {
      context.client.setQueryData(interviewKeys.detail(interview.id), interview)
      return context.client.invalidateQueries({ queryKey: interviewKeys.list })
    },
  })
}

export function useDeleteInterview() {
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.DELETE("/v1/interviews/{interview_id}", {
          params: { path: { interview_id: id } },
        }),
      ),
    onSuccess: (_data, id, _result, context) => {
      context.client.removeQueries({ queryKey: interviewKeys.detail(id) })
      return context.client.invalidateQueries({ queryKey: interviewKeys.list })
    },
  })
}
