import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api, isActive, type Run } from '../api.ts'
import { Button, Loading, Problem } from '../components/basics.tsx'
import ExampleNote from '../components/ExampleNote.tsx'
import { duration, plural } from '../format.ts'
import { useRunAction } from '../useRunAction.ts'
import Results from './Results.tsx'

/** One address for a run's whole life: the work, a question, and then the results. */
export default function RunPage() {
  const id = useParams().id!
  const { data: run, error } = useQuery({
    queryKey: ['run', id],
    queryFn: () => api.run(id),
    refetchInterval: (query) => (query.state.data && isActive(query.state.data.job) ? 700 : false),
  })
  if (!run) return <Loading error={error} />
  return (
    <>
      <p className="mb-2 text-sm">
        <Link to={`/datasets/${run.dataset_id}`}>{run.filename}</Link>
      </p>
      <h1 className="break-words">Predicting {run.target}</h1>
      <ExampleNote example={run.example} />
      <Problem error={error} />
      {run.state === 'working' && <Working run={run} />}
      {run.state === 'questions' && <Questions run={run} />}
      {run.state === 'stopped' && <Stopped run={run} />}
      {run.state === 'finished' && <Results run={run} />}
    </>
  )
}

const LOADING_AT_MOST = 90 // seconds; after that, something is wrong

function Working({ run }: { run: Run }) {
  const { job } = run
  // Just after the app starts, the pages are ready before the worker is.
  const loading = job.status === 'queued' && !run.worker
  const cancel = useRunAction(run, api.cancel)
  const steps = [
    ['checking', 'Check for leakage'],
    ['training', 'Train and compare the models'],
    run.task === 'regression'
      ? ['diagnosing', 'Look for problems in the data']
      : ['saving', 'Save the results'],
  ]
  const now =
    job.status === 'queued' && job.kind === 'check'
      ? -1
      : steps.findIndex(([stage]) => stage === job.stage)
  return (
    <div className="mt-8 max-w-2xl">
      <p role="status" className="text-xl font-bold">
        {job.cancelling ? 'Stopping' : loading ? 'Loading the part that trains models' : job.step}
      </p>
      <div
        role="progressbar"
        aria-label="Models trained"
        aria-valuenow={job.done}
        aria-valuemax={job.total || 1}
        className="mt-4 h-3 w-full rounded-full bg-line"
      >
        <div
          className="h-full rounded-full bg-ink transition-[width]"
          style={{ width: `${(100 * job.done) / (job.total || 1)}%` }}
        />
      </div>
      <p className="mt-1 text-sm text-slate">
        {job.seconds !== null && `Running for ${duration(job.seconds)}. `}
        {job.status === 'queued' &&
          job.ahead > 0 &&
          `${plural(job.ahead, 'job')} to finish first. `}
        {(job.stage === 'checking' || job.stage === 'diagnosing') &&
          job.status === 'running' &&
          'On a large file this takes about half a minute, and the bar stays still.'}
      </p>
      {job.waited > LOADING_AT_MOST && loading && (
        <Problem
          error={
            new Error('The part of the app that trains models is not running. Start the app again.')
          }
        />
      )}
      <ol className="my-6">
        {steps.map(([stage, name], place) => (
          <li
            key={stage}
            aria-current={place === now ? 'step' : undefined}
            className={`border-l-4 py-2 pl-4 ${place === now ? 'border-sun font-semibold' : place < now ? 'border-ink' : 'border-line text-slate'}`}
          >
            {name}
            {place < now && ': done'}
          </li>
        ))}
      </ol>
      <Button quiet disabled={job.cancelling || cancel.isPending} onClick={() => cancel.mutate()}>
        Cancel
      </Button>
      <Problem error={cancel.error} />
      <p className="mt-6 text-sm text-slate">You can close this page. The work carries on.</p>
    </div>
  )
}

function Questions({ run }: { run: Run }) {
  const [known, setKnown] = useState<Record<string, boolean>>({})
  const answer = useRunAction(run, api.answer)
  const suspects = run.suspects ?? []
  return (
    <div className="mt-6 max-w-2xl">
      <p>
        {suspects.length === 1 ? 'One column looks' : 'Some columns look'} too good to be true. A
        value that is only filled in later, or is calculated from {run.target}, would make the
        models look far better than they are. Only you can tell.
      </p>
      {suspects.map(({ column, question }) => (
        <fieldset key={column} className="mt-8 border-t-2 border-ink pt-4">
          <legend className="float-left mb-2 w-full font-bold break-words">{question}</legend>
          <div className="clear-both">
            {[true, false].map((value) => (
              <label key={String(value)} className="flex min-h-10 items-center gap-3">
                <input
                  type="radio"
                  className="size-4 shrink-0"
                  name={column}
                  checked={known[column] === value}
                  onChange={() => setKnown((old) => ({ ...old, [column]: value }))}
                />
                {value ? 'Yes, I would know it, so use it' : 'No, so leave it out'}
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <div className="mt-8">
        <Button
          disabled={answer.isPending || suspects.some(({ column }) => !(column in known))}
          onClick={() => answer.mutate(known)}
        >
          Train the models
        </Button>
        <Problem error={answer.error} />
      </div>
    </div>
  )
}

// These can work the next time. Any other error comes from the data or the choices.
const WORTH_RETRYING = ['interrupted', 'stopped', 'unexpected']

function Stopped({ run }: { run: Run }) {
  const navigate = useNavigate()
  const retry = useRunAction(run, api.retry)
  const { error } = run.job
  return (
    <div className="mt-6 max-w-2xl">
      {error ? <Problem error={new Error(error.message)} /> : <p>You cancelled this run.</p>}
      <div className="mt-6 flex flex-wrap gap-3">
        {(!error || WORTH_RETRYING.includes(error.code)) && (
          <Button disabled={retry.isPending} onClick={() => retry.mutate()}>
            Try again
          </Button>
        )}
        <Button quiet onClick={() => navigate(`/datasets/${run.dataset_id}/setup?from=${run.id}`)}>
          Make other choices
        </Button>
      </div>
      <Problem error={retry.error} />
    </div>
  )
}
