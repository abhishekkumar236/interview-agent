"use client"

import { useState } from "react"

import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"

import type { DocumentKind } from "../api"
import { DocumentList } from "./document-list"

type Filter = DocumentKind | "all"

export function DocumentsView() {
  const [filter, setFilter] = useState<Filter>("all")
  return (
    <div className="space-y-4">
      <Tabs
        value={filter}
        onValueChange={(value) => setFilter(value as Filter)}
      >
        <TabsList>
          <TabsTrigger value="all">All</TabsTrigger>
          <TabsTrigger value="resume">Resumes</TabsTrigger>
          <TabsTrigger value="job_description">Job descriptions</TabsTrigger>
        </TabsList>
      </Tabs>
      <DocumentList kind={filter} />
    </div>
  )
}
