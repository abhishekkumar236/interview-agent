import Link from "next/link"

export function Brand({ href = "/dashboard" }: { href?: string }) {
  return (
    <Link
      href={href}
      className="flex items-center gap-2 rounded-md text-sm font-semibold tracking-tight outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <span
        aria-hidden
        className="numeric grid size-7 place-items-center rounded-md bg-primary text-xs font-medium text-primary-foreground"
      >
        IC
      </span>
      Interview Coach
    </Link>
  )
}
