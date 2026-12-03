import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { DocumentsView } from "@/features/documents/components/documents-view"
import { UploadDialog } from "@/features/documents/components/upload-dialog"

export const metadata: Metadata = { title: "Documents" }

export default function DocumentsPage() {
  return (
    <>
      <PageHeader
        title="Documents"
        description="Your resumes and the job descriptions you're preparing for."
        actions={<UploadDialog />}
      />
      <DocumentsView />
    </>
  )
}
