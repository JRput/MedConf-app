// en-GB number formatting shared by <AnimatedNumber> and its screen-reader text.
import type { Format } from '@number-flow/react'

export type NumberFormatOptions = Format

export function formatNumber(value: number, options?: NumberFormatOptions): string {
  return new Intl.NumberFormat('en-GB', options as Intl.NumberFormatOptions).format(value)
}
