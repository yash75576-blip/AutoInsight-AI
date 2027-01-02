/** Four digits are enough to compare models. summary.py writes numbers the same way. */
export function number(value: number | null): string {
  if (value === null) return 'not available'
  if (Math.abs(value) >= 1000) return Math.round(value).toLocaleString('en-US')
  return String(Number(value.toPrecision(4)))
}

export const count = (value: number) => value.toLocaleString('en-US')

export const plural = (value: number, word: string) =>
  `${count(value)} ${word}${value === 1 ? '' : 's'}`

export function pValue(value: number): string {
  return value < 0.001 ? 'p below 0.001' : `p = ${value.toFixed(3)}`
}

export const when = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export function duration(seconds: number): string {
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`
}
