'use client'

import { Check, ChevronDown } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import type { DirectorySort } from '@/lib/directory-query'

const OPTIONS: { value: DirectorySort; label: string }[] = [
  { value: 'date', label: 'Date' },
  { value: 'newest', label: 'Newest' },
  { value: 'price', label: 'Price' },
  { value: 'relevance', label: 'Relevance' },
  { value: 'deadline', label: 'Deadline soonest' },
]

/** Relevance is only offered while a search term is set (there is nothing to rank otherwise). */
export function SortMenu({ value, onChange, hasQuery }: { value: DirectorySort; onChange: (sort: DirectorySort) => void; hasQuery: boolean }) {
  const options = OPTIONS.filter((o) => o.value !== 'relevance' || hasQuery)
  const current = options.find((o) => o.value === value) ?? OPTIONS[0]

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm" className="h-11 sm:h-8">
          Sort: {current.label}
          <ChevronDown />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {options.map((o) => (
          <DropdownMenuItem key={o.value} onSelect={() => onChange(o.value)}>
            {o.value === value && <Check className="size-4" />}
            {o.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
