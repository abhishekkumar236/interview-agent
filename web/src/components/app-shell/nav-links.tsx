"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Suspense } from "react"

import { cn } from "@/lib/utils"

import { isActive, NAV_ITEMS } from "./nav-items"

type Props = { onNavigate?: () => void }

/**
 * The links are part of the prerendered shell; which one is "active" depends on the URL,
 * known only at request time. So the shell shows plain links, and the highlighted
 * version streams in (Next.js 16 Cache Components: URL hooks belong inside <Suspense>).
 */
export function NavLinks(props: Props) {
  return (
    <Suspense fallback={<NavList pathname={null} {...props} />}>
      <CurrentNavList {...props} />
    </Suspense>
  )
}

function CurrentNavList(props: Props) {
  return <NavList pathname={usePathname()} {...props} />
}

function NavList({
  pathname,
  onNavigate,
}: Props & { pathname: string | null }) {
  return (
    <ul className="flex flex-col gap-0.5">
      {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
        const active = pathname !== null && isActive(pathname, href)
        return (
          <li key={href}>
            <Link
              href={href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex h-9 items-center gap-2.5 rounded-md px-2.5 text-sm transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                active
                  ? "bg-sidebar-accent font-medium text-sidebar-accent-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden />
              {label}
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
