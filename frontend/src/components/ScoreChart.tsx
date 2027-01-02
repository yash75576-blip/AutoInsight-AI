import type { ModelRow } from '../api.ts'
import { number } from '../format.ts'

interface Props {
  rows: ModelRow[]
  metric: string
  names: Record<string, string>
}

/** One line per model: a large dot for the average, and a small one for each round. */
export default function ScoreChart({ rows, metric, names }: Props) {
  const scores = rows.flatMap((row) => row.folds.map((fold) => fold[metric]))
  const known = scores.filter((score) => score !== null)
  if (!known.length) return null
  const ticks = roundTicks(Math.min(...known), Math.max(...known))
  const [low, high] = [ticks[0], ticks[ticks.length - 1]]
  const place = (value: number) => `${(100 * (value - low)) / (high - low)}%`

  return (
    <div className="mt-6 grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-5 text-sm">
      {rows.map((row) => {
        const average = row.average[metric]
        const rounds = row.folds.map((fold) => number(fold[metric])).join(', ')
        return (
          <div key={row.model} className="col-span-2 grid grid-cols-subgrid">
            <span className="flex max-w-28 items-center sm:max-w-none">{names[row.model]}</span>
            <div
              tabIndex={0}
              aria-label={`${names[row.model]}: average ${number(average)}, rounds ${rounds}`}
              className="group relative mx-3 h-11"
            >
              {ticks.map((tick) => (
                <i
                  key={tick}
                  className="absolute inset-y-0 w-px bg-line"
                  style={{ left: place(tick) }}
                />
              ))}
              {row.folds.map(
                (fold, round) =>
                  fold[metric] !== null && (
                    <i
                      key={round}
                      className="absolute top-1/2 size-2 -translate-1/2 rounded-full bg-data/35"
                      style={{ left: place(fold[metric]) }}
                    />
                  ),
              )}
              {average !== null && (
                <i
                  className="absolute top-1/2 size-3.5 -translate-1/2 rounded-full bg-data ring-2 ring-white"
                  style={{ left: place(average) }}
                />
              )}
              <span className="pointer-events-none absolute bottom-full left-0 z-10 hidden w-max max-w-full rounded bg-ink px-3 py-2 text-white group-hover:block group-focus:block">
                <strong>{number(average)}</strong> on average. Rounds: {rounds}
              </span>
            </div>
          </div>
        )
      })}
      <div className="relative col-start-2 mx-3 h-6 text-slate tabular-nums" aria-hidden="true">
        {ticks.map((tick) => (
          <span key={tick} className="absolute -translate-x-1/2" style={{ left: place(tick) }}>
            {number(tick)}
          </span>
        ))}
      </div>
    </div>
  )
}

/** Clean numbers that cover the data, such as 0, 50, 100. */
function roundTicks(low: number, high: number): number[] {
  const rough = (high - low || Math.abs(high) || 1) / 4
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 5, 10].map((size) => size * power).find((size) => size >= rough)!
  const first = Math.floor(low / step)
  const last = Math.max(Math.ceil(high / step), first + 1)
  return Array.from({ length: last - first + 1 }, (_, place) => (first + place) * step)
}
