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

/** Signs in: the API's tokens go into httpOnly cookies, never to the page. */
export async function POST(request: NextRequest) {
  if (!isSameOrigin(request)) {
    return problemResponse(
      403,
      "forbidden_origin",
      "Request from another site.",
    )
  }
  try {
    const upstream = await backendFetch("/v1/auth/login", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: await request.text(),
      clientIp: clientIpOf(request),
    })
    if (!upstream.ok) return passThrough(upstream)

    const response = NextResponse.json({ signedIn: true })
    setSession(response, tokenPairSchema.parse(await upstream.json()))
    return response
  } catch (error) {
    if (error instanceof BackendUnavailableError) return backendUnavailable()
    throw error
  }
}
