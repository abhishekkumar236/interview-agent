import { send } from "@/lib/api/client"

export type Credentials = { email: string; password: string }

// These go to our own route handlers (not the API proxy): they turn tokens into cookies.

export async function signIn(credentials: Credentials): Promise<void> {
  await send("/api/auth/login", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(credentials),
  })
}

export async function register(credentials: Credentials): Promise<void> {
  await send("/api/auth/register", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(credentials),
  })
}

export async function signOut(): Promise<void> {
  await send("/api/auth/logout", { method: "POST" })
}
