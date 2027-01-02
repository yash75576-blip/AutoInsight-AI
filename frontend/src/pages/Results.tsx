import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { api, isActive, type Results as ResultsData, type Run } from '../api.ts'
import { Button, Loading, Problem, Section, Wide } from '../components/basics.tsx'
import Findings from '../components/Findings.tsx'
import ScoreChart from '../components/ScoreChart.tsx'
import { count, number, plural } from '../format.ts'
import { useRunAction } from '../useRunAction.ts'

export default function Results({ run }: { run: Run }) {
  const id = String(run.id)
  const { data, error } = useQuery({
    // Opening the test set changes the results, so each finished job asks for them again.
    queryKey: ['results', id, run.job.id, run.job.status],
    queryFn: () => api.results(id),
    placeholderData: keepPreviousData,
  })
  if (!data) return <Loading error={error} />
  const { results, names } = data
  const [first, ...others] = data.summary
  return (
    <>
      <div className="mt-6 rounded-lg bg-sun p-6 sm:p-8">
        <p className="max-w-3xl text-xl leading-snug font-bold text-balance sm:text-2xl">{first}</p>
        {others.map((sentence) => (
          <p key={sentence} className="mt-3 max-w-3xl">
            {sentence}
          </p>
        ))}
      </div>
      <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2">
        <a href={`/api/runs/${id}/report`} target="_blank" rel="noreferrer">
          Open the report
        </a>
        <a href={`/api/runs/${id}/report?download=true`}>Save the report as a file</a>
        <Link to={`/datasets/${run.dataset_id}/setup?from=${id}`}>Make other choices</Link>
      </p>

      <Leaderboard data={data} />
      <TestSet run={run} data={data} />

      <Section title="Problems in the data">
        {results.diagnosis ? (
          <Findings diagnosis={results.diagnosis} names={names} />
        ) : (
          <p className="mt-3 max-w-2xl">{results.no_diagnosis?.message}</p>
        )}
      </Section>

      <Section title="What was used">
        <dl className="mt-3 grid gap-x-8 gap-y-2 sm:grid-cols-[12rem_minmax(0,1fr)] [&>dt]:font-semibold">
          <dt>Columns</dt>
          <dd className="break-words">{results.inputs.join(', ')}</dd>
          {results.settings.leave_out.length > 0 && (
            <>
              <dt>Left out by choice</dt>
              <dd className="break-words">{results.settings.leave_out.join(', ')}</dd>
            </>
          )}
          {results.leakage_suspects.length > 0 && (
            <>
              <dt>Possible leakage</dt>
              <dd className="break-words">
                Used, although each predicts {results.settings.target} almost perfectly alone:{' '}
                {results.leakage_suspects.map((suspect) => suspect.column).join(', ')}
              </dd>
            </>
          )}
          <dt>Rows</dt>
          <dd>
            {count(results.rows.development)} to compare the models, and {count(results.rows.test)}{' '}
            locked away for the final check.
            {results.rows.without_target > 0 &&
              ` ${plural(results.rows.without_target, 'row')} had no value for ${results.settings.target}.`}
            {results.rows.without_time > 0 &&
              ` ${plural(results.rows.without_time, 'row')} had no readable time.`}
          </dd>
          <dt>Split</dt>
          <dd>{names.splits[results.split]}</dd>
        </dl>
      </Section>
    </>
  )
}

function Leaderboard({ data: { results, names } }: { data: ResultsData }) {
  const main = results.main_metric
  const metrics = Object.keys(results.leaderboard[0].average)
  return (
    <Section title="How the models compare">
      <p className="mt-1 max-w-2xl text-slate">
        {names.metrics[main].name}, where {results.lower_is_better ? 'lower' : 'higher'} is better.{' '}
        {names.metrics[main].help} The large dot is the average, and each small dot is one of{' '}
        {results.settings.n_folds} rounds on rows the model had not seen.
      </p>
      <ScoreChart rows={results.leaderboard} metric={main} names={names.models} />
      <div className="mt-6" />
      <Wide>
        <table className="w-full min-w-2xl tabular-nums">
          <thead>
            <tr>
              <th>Model</th>
              {metrics.map((metric) => (
                <th key={metric} title={names.metrics[metric].help}>
                  {names.metrics[metric].name}
                </th>
              ))}
              <th>{names.metrics[main].name} on rows it trained on</th>
            </tr>
          </thead>
          <tbody>
            {results.leaderboard.map((row, place) => (
              <tr key={row.model} className={place === 0 ? 'font-bold' : ''}>
                <td>{names.models[row.model]}</td>
                {metrics.map((metric) => (
                  <td key={metric}>
                    {number(row.average[metric])}
                    {row.spread[metric] !== null && (
                      <span className="font-normal text-slate">
                        {' '}
                        ± {number(row.spread[metric])}
                      </span>
                    )}
                  </td>
                ))}
                <td>{number(row.training_average[main])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Wide>
      <p className="mt-3 max-w-2xl text-sm text-slate">
        The number after ± is the spread over the rounds. If a model does much better on the rows it
        trained on, it has memorised some of them.
      </p>
    </Section>
  )
}

function TestSet({ run, data: { results, test_set, names } }: { run: Run; data: ResultsData }) {
  const best = results.leaderboard[0].model
  const [model, setModel] = useState(best)
  const open = useRunAction(run, (id, again: boolean) => api.openTestSet(id, model, again))
  const openings = test_set?.openings ?? []
  const busy = isActive(run.job)
  const metrics = Object.keys(results.leaderboard[0].average)
  const failed = run.job.kind === 'open_test' ? run.job.error : null

  return (
    <Section title="Final check on locked rows">
      <p className="mt-1 max-w-2xl text-slate">
        {count(results.rows.test)} rows were locked away before anything else. Choose one model
        first, then open them once. That gives a score nobody could have influenced.
      </p>
      {openings.length > 0 && (
        <div className="mt-4">
          {openings.length > 1 && (
            <p className="mb-3 max-w-2xl border-l-4 border-warn bg-warn/5 px-4 py-3">
              The locked rows were opened {openings.length} times. Looking more than once makes the
              scores less trustworthy, because the better one may be luck.
            </p>
          )}
          <Wide>
            <table className="w-full min-w-md tabular-nums">
              <thead>
                <tr>
                  <th>Model</th>
                  {metrics.map((metric) => (
                    <th key={metric}>{names.metrics[metric].name}</th>
                  ))}
                  <th>Opened</th>
                </tr>
              </thead>
              <tbody>
                {openings.map((opening) => (
                  <tr key={opening.opened_at}>
                    <td>{names.models[opening.model]}</td>
                    {metrics.map((metric) => (
                      <td key={metric}>{number(opening.scores[metric])}</td>
                    ))}
                    <td>{new Date(opening.opened_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Wide>
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <select
          aria-label="Model to check"
          value={model}
          disabled={busy}
          onChange={(event) => setModel(event.target.value)}
        >
          {results.leaderboard.map((row) => (
            <option key={row.model} value={row.model}>
              {names.models[row.model]}
            </option>
          ))}
        </select>
        <Button
          quiet={openings.length > 0}
          disabled={busy || open.isPending}
          onClick={() => open.mutate(openings.length > 0)}
        >
          {openings.length > 0 ? 'Open again anyway' : 'Open the locked rows'}
        </Button>
        {busy && run.job.kind === 'open_test' && <span role="status">{run.job.step}…</span>}
      </div>
      <Problem error={open.error ?? (failed && new Error(failed.message))} />
    </Section>
  )
}
