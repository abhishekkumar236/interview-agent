import { Brand } from "@/components/app-shell/brand"
import { ScoreBadge } from "@/components/score-badge"

/** Sign-in and sign-up: the form, and on wide screens a preview of what a session looks like. */
export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <div className="flex flex-col px-4 py-8 sm:px-8">
        <Brand href="/login" />
        <div className="flex flex-1 items-center justify-center py-10">
          <div className="w-full max-w-sm">{children}</div>
        </div>
      </div>
      <aside className="hidden border-l bg-sidebar lg:flex lg:flex-col lg:justify-center lg:px-12">
        <div className="max-w-md space-y-4">
          <p className="text-sm font-medium text-primary">
            Practise for the job you want
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-balance">
            Questions built from your resume and the role, with feedback on
            every answer.
          </h2>
          <div className="space-y-3 rounded-lg border bg-card p-4 shadow-xs">
            <p className="numeric text-xs text-primary">Question 2 of 5</p>
            <p className="font-medium text-pretty">
              At Brightleaf Foods you cut acquisition cost by 30%. How did you
              decide where to move the budget?
            </p>
            <div className="flex items-start justify-between gap-3 rounded-md bg-muted/60 p-3">
              <p className="text-sm text-muted-foreground">
                Clear result and numbers. Next time, say what you did personally
                before the outcome.
              </p>
              <ScoreBadge score={4} />
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}
