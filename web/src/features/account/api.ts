import { useMutation, useQuery } from "@tanstack/react-query"

import { api, unwrap, type Schemas } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"

export type Me = Schemas["UserResponse"]
export type Profile = Schemas["ProfileResponse"]
export type ProfileInput = Schemas["ProfileRequest"]

export const accountKeys = {
  me: ["me"] as const,
  profile: ["profile"] as const,
}

export function useMe() {
  return useQuery({
    queryKey: accountKeys.me,
    queryFn: () => unwrap(api.GET("/v1/me")),
    staleTime: 5 * 60_000,
  })
}

/** The profile, or null if the user hasn't created one yet (the API answers 404). */
export function useProfile() {
  return useQuery({
    queryKey: accountKeys.profile,
    queryFn: async (): Promise<Profile | null> => {
      try {
        return await unwrap(api.GET("/v1/profile"))
      } catch (error) {
        if (error instanceof ApiError && error.code === "profile_not_found")
          return null
        throw error
      }
    },
  })
}

export function useSaveProfile() {
  return useMutation({
    mutationFn: (input: ProfileInput) =>
      unwrap(api.PUT("/v1/profile", { body: input })),
    onSuccess: (profile, _input, _result, context) => {
      context.client.setQueryData(accountKeys.profile, profile)
    },
  })
}

export function useDeleteAccount() {
  return useMutation({
    mutationFn: (password: string) =>
      unwrap(api.DELETE("/v1/me", { body: { password } })),
  })
}
