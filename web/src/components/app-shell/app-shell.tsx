"use client"

import { Menu, Plus } from "lucide-react"
import Link from "next/link"
import { useState, type ReactNode } from "react"

import { Button } from "@/components/ui/button"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet"

import { Brand } from "./brand"
import { NavLinks } from "./nav-links"
import { UserMenu } from "./user-menu"

/**
 * Desktop: a fixed left rail. Phone: a top bar whose menu opens the same navigation
 * in a sheet. `min-w-0` on the content column lets wide children shrink instead of
 * pushing the page sideways.
 */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh">
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r bg-sidebar md:flex">
        <div className="flex h-14 items-center border-b px-4">
          <Brand />
        </div>
        <div className="p-3">
          <NewInterviewButton />
        </div>
        <nav aria-label="Main" className="flex-1 overflow-y-auto px-3">
          <NavLinks />
        </nav>
        <div className="border-t p-3">
          <UserMenu />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <MobileHeader />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  )
}

function NewInterviewButton({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <Button asChild className="w-full justify-start">
      <Link href="/interviews/new" onClick={onNavigate}>
        <Plus aria-hidden /> New interview
      </Link>
    </Button>
  )
}

function MobileHeader() {
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-background/90 px-4 backdrop-blur md:hidden">
      <Brand />
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Open menu">
            <Menu aria-hidden />
          </Button>
        </SheetTrigger>
        <SheetContent side="left" className="flex w-72 flex-col gap-0 p-0">
          <SheetHeader className="h-14 justify-center border-b px-4">
            <SheetTitle className="sr-only">Menu</SheetTitle>
            <SheetDescription className="sr-only">
              Pages of Interview Coach
            </SheetDescription>
            <Brand />
          </SheetHeader>
          <div className="p-3">
            <NewInterviewButton onNavigate={close} />
          </div>
          <nav aria-label="Main" className="flex-1 overflow-y-auto px-3">
            <NavLinks onNavigate={close} />
          </nav>
          <div className="border-t p-3">
            <UserMenu />
          </div>
        </SheetContent>
      </Sheet>
    </header>
  )
}
