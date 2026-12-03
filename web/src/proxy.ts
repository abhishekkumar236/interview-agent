import { NextResponse, type NextRequest } from "next/server"

import { APP_PATHS, REFRESH_COOKIE, safeNextPath } from "@/lib/session-cookies"

/**
 * Runs before a page renders. An optimistic check only: "has a session cookie or not".
 * Whether the session is really valid is decided by the API on every data request.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl
  const signedIn = request.cookies.has(REFRESH_COOKIE)
  const isAppPath = APP_PATHS.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`),
  )

  if (pathname === "/") {
    return redirect(request, signedIn ? "/dashboard" : "/login")
  }
  if (isAppPath && !signedIn) {
    const login = new URL("/login", request.url)
    login.searchParams.set("next", `${pathname}${search}`)
    return NextResponse.redirect(login)
  }
  if ((pathname === "/login" || pathname === "/register") && signedIn) {
    return redirect(
      request,
      safeNextPath(request.nextUrl.searchParams.get("next")),
    )
  }
  return NextResponse.next()
}

function redirect(request: NextRequest, path: string) {
  return NextResponse.redirect(new URL(path, request.url))
}

export const config = {
  matcher: [
    "/",
    "/login",
    "/register",
    "/dashboard/:path*",
    "/interviews/:path*",
    "/documents/:path*",
    "/settings/:path*",
  ],
}
