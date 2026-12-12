import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

export const inputClass =
  'h-10 w-full min-w-0 rounded-md border border-border bg-surface px-3 text-base md:text-sm text-fg shadow-xs placeholder:text-fg-subtle outline-none transition-[border-color,box-shadow] duration-150 focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35 aria-invalid:border-danger disabled:opacity-50'

export const textareaClass =
  'w-full min-w-0 rounded-md border border-border bg-surface px-3 py-2.5 text-base md:text-sm text-fg shadow-xs placeholder:text-fg-subtle outline-none transition-[border-color,box-shadow] duration-150 focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35 aria-invalid:border-danger'

export function Field({
  id, label, required, error, hint, className, children,
}: {
  id: string
  label: string
  required?: boolean
  error?: string
  hint?: string
  className?: string
  children: ReactNode
}) {
  return (
    <div className={cn('space-y-1.5', className)}>
      <label htmlFor={id} className="block text-[0.8125rem] font-medium text-fg">
        {label}
        {required && <span className="text-danger-text"> *</span>}
      </label>
      {children}
      {hint && !error && <p id={`${id}-hint`} className="type-small text-fg-muted">{hint}</p>}
      {error && <p id={`${id}-error`} role="alert" className="type-small text-danger-text">{error}</p>}
    </div>
  )
}
