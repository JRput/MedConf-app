'use client'

import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { DirectoryView } from '@/lib/for-you'

const LABEL: Record<DirectoryView, string> = { all: 'All events', foryou: 'For you' }

/**
 * All / For you (UX Brief E §1, owner decision 8). The tab lives in the URL (?view=foryou), so switching keeps every
 * filter and a refresh or shared link opens the same tab; "All" is the default. Manual activation: arrow keys move
 * focus, Enter or Space switches (a switch is a navigation, so it never fires on focus alone).
 */
export function DirectoryTabs({ value, onChange }: { value: DirectoryView; onChange: (view: DirectoryView) => void }) {
  return (
    <Tabs value={value} onValueChange={(v) => onChange(v === 'foryou' ? 'foryou' : 'all')} activationMode="manual" className="min-w-0">
      <TabsList variant="line" className="h-11 w-full justify-start gap-1 border-b border-border pb-0 sm:w-max" aria-label="Directory view">
        {(['all', 'foryou'] as const).map((v) => (
          <TabsTrigger
            key={v}
            value={v}
            className="h-11 flex-none rounded-none px-3 text-[0.9375rem] text-fg-muted data-[state=active]:text-fg-strong group-data-[orientation=horizontal]/tabs:after:bottom-0"
          >
            {LABEL[v]}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  )
}
