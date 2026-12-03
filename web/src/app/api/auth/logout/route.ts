import { NextResponse, type NextRequest } from "next/server"

import {
  BackendUnavailableError,
  backendFetch,
  clientIpOf,
  isSameOrigin,
  problemResponse,
} from "@/lib/server/backend"
import { clearSession, readSession } from "@/lib/server/session"

/**
 * Ends the session on the API (revokes the refresh token's family) and clears the
 * cookies. The cookies are cleared even if the API can't be reached, so the browser
 * is signed out either way.
 */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return problemResponse(
      403,
      "forbidden_origin",
      "Request from another site.",
    )
  }
  const { refresh } = readSession(request)
  if (refresh) {
    try {
      await backendFetch("/v1/auth/logout", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
        clientIp: clientIpOf(request),
      })
    } catch (error) {
      if (!(error instanceof BackendUnavailableError)) throw error
      console.warn("logout: API unreachable; cookies cleared anyway")
    }
  }
  const response = new NextResponse(null, { status: 204 })
  clearSession(response)
  return response
}
