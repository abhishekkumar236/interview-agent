import { NextResponse, type NextRequest } from "next/server"

import {
  BackendUnavailableError,
  backendFetch,
  backendUnavailable,
  clientIpOf,
  isSameOrigin,
  passThrough,
  problemResponse,
  tokenPairSchema,
} from "@/lib/server/backend"
import { setSession } from "@/lib/server/session"

/** Creates the account, then signs straight in, so the user lands on the dashboard. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return problemResponse(
      403,
      "forbidden_origin",
      "Request from another site.",
    )
  }
  const credentials = await request.text()
  const clientIp = clientIpOf(request)
  try {
    const registered = await backendFetch("/v1/auth/register", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: credentials,
      clientIp,
    })
    if (!registered.ok) return passThrough(registered)

    const login = await backendFetch("/v1/auth/login", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: credentials,
      clientIp,
    })
    if (!login.ok) return passThrough(login)

    const response = NextResponse.json({ signedIn: true }, { status: 201 })
    setSession(response, tokenPairSchema.parse(await login.json()))
    return response
  } catch (error) {
    if (error instanceof BackendUnavailableError) return backendUnavailable()
    throw error
  }
}
