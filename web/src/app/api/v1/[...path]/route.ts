import { NextResponse, type NextRequest } from "next/server"

import {
  BackendUnavailableError,
  backendFetch,
  backendUnavailable,
  clientIpOf,
  isSameOrigin,
  problemResponse,
  type TokenPair,
} from "@/lib/server/backend"
import {
  clearSession,
  readSession,
  refreshOnce,
  setSession,
} from "@/lib/server/session"

/**
 * The proxy between the browser and the API: /api/v1/* -> API /v1/*.
 *
 * 1. Adds the access token from the httpOnly cookie as `Authorization: Bearer ...`.
 * 2. If the access token is missing or rejected, refreshes once and retries.
 * 3. Streams the API's response back unchanged (JSON, or the interview's SSE).
 * 4. Writes rotated tokens back into the cookies, or clears them when the session ended.
 */
async function handle(
  request: NextRequest,
  context: RouteContext<"/api/v1/[...path]">,
) {
  if (!isSameOrigin(request)) {
    return problemResponse(
      403,
      "forbidden_origin",
      "Request from another site.",
    )
  }
  const { path } = await context.params
  const target = `/v1/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`
  const clientIp = clientIpOf(request)
  // Read the body once, so it can be sent again after a token refresh (uploads are <= 5 MB).
  const body = ["GET", "HEAD"].includes(request.method)
    ? undefined
    : await request.arrayBuffer()
  const session = readSession(request)

  const send = (accessToken: string | null) => {
    const headers = new Headers()
    for (const name of ["content-type", "accept"]) {
      const value = request.headers.get(name)
      if (value) headers.set(name, value)
    }
    if (accessToken) headers.set("authorization", `Bearer ${accessToken}`)
    return backendFetch(target, {
      method: request.method,
      headers,
      body,
      clientSignal: request.signal,
      clientIp,
    })
  }

  try {
    let refreshed: TokenPair | null = null
    let accessToken = session.access
    if (!accessToken && session.refresh) {
      refreshed = await refreshOnce(session.refresh, clientIp)
      accessToken = refreshed?.access_token ?? null
    }

    let upstream = await send(accessToken)
    if (upstream.status === 401 && session.refresh && !refreshed) {
      refreshed = await refreshOnce(session.refresh, clientIp)
      if (refreshed) {
        await upstream.body?.cancel()
        upstream = await send(refreshed.access_token)
      }
    }

    const response = new NextResponse(upstream.body, {
      status: upstream.status,
      headers: copyHeaders(upstream.headers),
    })
    if (refreshed) {
      setSession(response, refreshed)
    } else if (upstream.status === 401 && session.refresh) {
      clearSession(response) // the session has ended; the browser will go to sign-in
    }
    return response
  } catch (error) {
    if (error instanceof BackendUnavailableError) return backendUnavailable()
    throw error
  }
}

function copyHeaders(upstream: Headers): Headers {
  const headers = new Headers()
  for (const name of [
    "content-type",
    "retry-after",
    "x-request-id",
    "www-authenticate",
  ]) {
    const value = upstream.get(name)
    if (value) headers.set(name, value)
  }
  if (upstream.get("content-type")?.startsWith("text/event-stream")) {
    // No buffering or compression on the way: each event must reach the browser at once.
    headers.set("cache-control", "no-cache, no-transform")
    headers.set("x-accel-buffering", "no")
  }
  return headers
}

export { handle as DELETE, handle as GET, handle as POST, handle as PUT }
