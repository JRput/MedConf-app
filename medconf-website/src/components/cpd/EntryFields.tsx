'use client'

import { CPD_CATEGORIES, CPD_EVENT_TYPES, CPD_FORMATS, CPD_LIMITS, REFLECTION_PROMPTS } from '@/lib/cpd/types'
import { CPD_MAX_DATE, CPD_MIN_DATE, type CpdFormErrors, type CpdFormValues } from '@/lib/cpd/entries'
import { CATEGORY_LABELS, FORMAT_LABELS } from '@/lib/cpd/csv'
import { EVENT_TYPE_LABELS } from '@/lib/cpd/totals'
import { Field, inputClass, textareaClass } from './fields'

export function EntryFields({
  idPrefix, values, errors, onChange, withReflection,
}: {
  idPrefix: string
  values: CpdFormValues
  errors: CpdFormErrors
  onChange: <K extends keyof CpdFormValues>(key: K, value: CpdFormValues[K]) => void
  /** The add form includes the reflection; existing entries autosave theirs separately. */
  withReflection?: boolean
}) {
  const id = (k: string) => `${idPrefix}-${k}`
  const inv = (k: keyof CpdFormValues) => (errors[k] ? true : undefined)
  const desc = (k: keyof CpdFormValues) => (errors[k] ? `${id(k)}-error` : undefined)
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field id={id('title')} label="Event title" required error={errors.title} className="sm:col-span-2">
        <input id={id('title')} className={inputClass} value={values.title} maxLength={CPD_LIMITS.title}
          aria-invalid={inv('title')} aria-describedby={desc('title')} aria-required
          onChange={e => onChange('title', e.target.value)} />
      </Field>
      <Field id={id('organiser')} label="Organiser" error={errors.organiser} className="sm:col-span-2">
        <input id={id('organiser')} className={inputClass} value={values.organiser} maxLength={CPD_LIMITS.organiser}
          aria-invalid={inv('organiser')} aria-describedby={desc('organiser')}
          onChange={e => onChange('organiser', e.target.value)} />
      </Field>
      <Field id={id('start')} label="Start date" required error={errors.start_date}>
        <input id={id('start')} type="date" min={CPD_MIN_DATE} max={CPD_MAX_DATE} className={inputClass} value={values.start_date}
          aria-invalid={inv('start_date')} aria-describedby={errors.start_date ? `${id('start')}-error` : undefined} aria-required
          onChange={e => onChange('start_date', e.target.value)} />
      </Field>
      <Field id={id('end')} label="End date" error={errors.end_date} hint="Leave blank for a one-day event.">
        <input id={id('end')} type="date" min={CPD_MIN_DATE} max={CPD_MAX_DATE} className={inputClass} value={values.end_date}
          aria-invalid={inv('end_date')} aria-describedby={errors.end_date ? `${id('end')}-error` : `${id('end')}-hint`}
          onChange={e => onChange('end_date', e.target.value)} />
      </Field>
      <Field id={id('format')} label="Format" error={errors.format}>
        <select id={id('format')} className={inputClass} value={values.format}
          onChange={e => onChange('format', e.target.value as CpdFormValues['format'])}>
          <option value="">Not set</option>
          {CPD_FORMATS.map(f => <option key={f} value={f}>{FORMAT_LABELS[f]}</option>)}
        </select>
      </Field>
      <Field id={id('location')} label="Location" error={errors.location} hint="A town or venue, or “Online”.">
        <input id={id('location')} className={inputClass} value={values.location} maxLength={CPD_LIMITS.location}
          aria-invalid={inv('location')} aria-describedby={errors.location ? `${id('location')}-error` : `${id('location')}-hint`}
          onChange={e => onChange('location', e.target.value)} />
      </Field>
      <Field id={id('type')} label="Type" error={errors.event_type}>
        <select id={id('type')} className={inputClass} value={values.event_type}
          onChange={e => onChange('event_type', e.target.value as CpdFormValues['event_type'])}>
          <option value="">Not set</option>
          {CPD_EVENT_TYPES.map(t => <option key={t} value={t}>{EVENT_TYPE_LABELS[t]}</option>)}
        </select>
      </Field>
      <Field id={id('category')} label="Category" error={errors.cpd_category}>
        <select id={id('category')} className={inputClass} value={values.cpd_category}
          onChange={e => onChange('cpd_category', e.target.value as CpdFormValues['cpd_category'])}>
          <option value="">Not set</option>
          {CPD_CATEGORIES.map(c => <option key={c} value={c}>{CATEGORY_LABELS[c]}</option>)}
        </select>
      </Field>
      <Field id={id('points')} label="CPD points" error={errors.points} hint="Check your certificate. Halves are fine, for example 1.5.">
        <input id={id('points')} type="number" inputMode="decimal" min={0} max={CPD_LIMITS.maxPoints} step={0.5}
          className={inputClass} value={values.points}
          aria-invalid={inv('points')} aria-describedby={errors.points ? `${id('points')}-error` : `${id('points')}-hint`}
          onChange={e => onChange('points', e.target.value)} />
      </Field>
      <Field id={id('cert')} label="Certificate note" error={errors.certificate_note} hint="For example a certificate number.">
        <input id={id('cert')} className={inputClass} value={values.certificate_note} maxLength={CPD_LIMITS.certificateNote}
          aria-invalid={inv('certificate_note')} aria-describedby={errors.certificate_note ? `${id('cert')}-error` : `${id('cert')}-hint`}
          onChange={e => onChange('certificate_note', e.target.value)} />
      </Field>
      {withReflection && (
        <Field id={id('reflection')} label="Reflection" error={errors.reflection} className="sm:col-span-2">
          <textarea id={id('reflection')} rows={4} className={textareaClass} value={values.reflection}
            maxLength={CPD_LIMITS.reflection} placeholder={REFLECTION_PROMPTS.join('\n')}
            aria-invalid={inv('reflection')} aria-describedby={desc('reflection')}
            onChange={e => onChange('reflection', e.target.value)} />
        </Field>
      )}
    </div>
  )
}
