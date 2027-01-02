import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { api, type Column, type NewRun, type Profile, type Split, type Task } from '../api.ts'
import { Button, Loading, Problem } from '../components/basics.tsx'

export default function SetupPage() {
  const id = useParams().id!
  const from = useSearchParams()[0].get('from') // the run that "Make other choices" came from
  const { data, error } = useQuery({ queryKey: ['dataset', id], queryFn: () => api.dataset(id) })
  const earlier = useQuery({
    queryKey: ['run', from],
    queryFn: () => api.run(from!),
    enabled: from !== null,
  })
  if (!data || earlier.isLoading) return <Loading error={error} />
  return <Setup id={id} profile={data} earlier={earlier.data?.choices} />
}

function Setup({ id, profile, earlier }: { id: string; profile: Profile; earlier?: NewRun }) {
  const navigate = useNavigate()
  const [target, setTarget] = useState(earlier?.target ?? '')
  // null: follow the suggestion
  const [chosenTask, setChosenTask] = useState<Task | null>(earlier?.task ?? null)
  const [split, setSplit] = useState<Split>(earlier?.split ?? 'random')
  const [splitColumn, setSplitColumn] = useState(earlier?.split_column ?? '')
  const [leaveOut, setLeaveOut] = useState<string[]>(earlier?.leave_out ?? [])
  const [folds, setFolds] = useState(earlier?.n_folds ?? 5)

  const suggestion = useQuery({
    queryKey: ['task', id, target, profile.columns.find((one) => one.name === target)?.type],
    queryFn: () => api.suggestTask(id, target),
    enabled: target !== '',
  })
  const task = chosenTask ?? suggestion.data?.task
  const start = useMutation({
    mutationFn: () =>
      api.startRun(id, {
        target,
        task: task!,
        split,
        split_column: split === 'random' ? null : splitColumn,
        leave_out: leaveOut.filter((name) => name !== target),
        n_folds: folds,
      }),
    onSuccess: (run) => navigate(`/runs/${run.id}`),
  })
  const ready = suggestion.data && task && (split === 'random' || splitColumn)
  const others = profile.columns.filter((column) => column.name !== target)

  return (
    <>
      <p className="mb-2 text-sm">
        <Link to={`/datasets/${id}`}>{profile.filename}</Link>
      </p>
      <h1>Choose what to predict</h1>

      <Question title="Which column do you want to predict?">
        <select
          aria-label="Column to predict"
          value={target}
          onChange={(event) => {
            setTarget(event.target.value)
            setChosenTask(null)
          }}
        >
          <option value="">Choose a column</option>
          {profile.columns.map((column) => (
            <option key={column.name}>{column.name}</option>
          ))}
        </select>
        <Problem error={suggestion.error} />
        {suggestion.data && (
          <div className="mt-5">
            <p className="mb-2 text-slate">{suggestion.data.reason}.</p>
            <Choice name="task" on={task === 'regression'} pick={() => setChosenTask('regression')}>
              It is an amount (regression)
            </Choice>
            <Choice
              name="task"
              on={task === 'classification'}
              pick={() => setChosenTask('classification')}
            >
              It is a group or a yes or no (classification)
            </Choice>
          </div>
        )}
      </Question>

      <Question title="How do the rows belong together?">
        <p className="mb-2 max-w-2xl text-slate">
          This decides which rows are kept apart for scoring. A wrong choice makes every score look
          too good.
        </p>
        <Choice name="split" on={split === 'random'} pick={() => setSplit('random')}>
          Every row stands on its own
        </Choice>
        <Choice
          name="split"
          on={split === 'group'}
          pick={() => {
            setSplit('group')
            setSplitColumn('')
          }}
        >
          Several rows can be about the same person or thing
        </Choice>
        {split === 'group' && (
          <ColumnChoice
            label="Column that names the person or thing"
            columns={likelyGroups(others)}
            value={splitColumn}
            onChange={setSplitColumn}
          />
        )}
        <Choice
          name="split"
          on={split === 'time'}
          pick={() => {
            setSplit('time')
            setSplitColumn('')
          }}
        >
          The rows have a time order, and the model will predict the future
        </Choice>
        {split === 'time' && (
          <ColumnChoice
            label="Column that holds the time"
            columns={likelyTimes(others)}
            value={splitColumn}
            onChange={setSplitColumn}
          />
        )}
      </Question>

      <Question title="Which columns may the models learn from?">
        <p className="mb-2 max-w-2xl text-slate">
          Untick anything you would not know yet when you make a prediction. IDs and free text are
          never used.
        </p>
        <div className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-3">
          {others.map(({ name, type }) => {
            const unusable = type === 'identifier' || type === 'text'
            return (
              <label key={name} className="flex min-h-10 min-w-0 items-center gap-3">
                <input
                  type="checkbox"
                  className="size-4 shrink-0"
                  disabled={unusable}
                  checked={!unusable && !leaveOut.includes(name)}
                  onChange={(event) =>
                    setLeaveOut((old) =>
                      event.target.checked ? old.filter((one) => one !== name) : [...old, name],
                    )
                  }
                />
                <span className={`min-w-0 break-words ${unusable ? 'text-slate' : ''}`}>
                  {name}
                  {unusable && (type === 'text' ? ' (free text)' : ' (ID)')}
                </span>
              </label>
            )
          })}
        </div>
      </Question>

      <Question title="How many rounds of scoring?">
        <select
          aria-label="Rounds of scoring"
          value={folds}
          onChange={(event) => setFolds(Number(event.target.value))}
        >
          <option value={3}>3 (faster)</option>
          <option value={5}>5 (usual)</option>
          <option value={10}>10 (slower, steadier)</option>
        </select>
      </Question>

      <div className="mt-10">
        <Button disabled={!ready || start.isPending} onClick={() => start.mutate()}>
          Compare the models
        </Button>
        <Problem error={start.error} />
      </div>
    </>
  )
}

function Question({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="mt-10 min-w-0 border-t border-line pt-5">
      <legend className="float-left mb-3 w-full text-xl font-bold">{title}</legend>
      <div className="clear-both">{children}</div>
    </fieldset>
  )
}

function Choice(props: { name: string; on: boolean; pick: () => void; children: ReactNode }) {
  return (
    <label className="flex min-h-10 items-center gap-3">
      <input
        type="radio"
        className="size-4 shrink-0"
        name={props.name}
        checked={props.on}
        onChange={props.pick}
      />
      {props.children}
    </label>
  )
}

function ColumnChoice(props: {
  label: string
  columns: Column[]
  value: string
  onChange: (name: string) => void
}) {
  return (
    <label className="mb-3 ml-7 block text-sm">
      <span className="mb-1 block">{props.label}</span>
      <select value={props.value} onChange={(event) => props.onChange(event.target.value)}>
        <option value="">Choose a column</option>
        {props.columns.map((column) => (
          <option key={column.name}>{column.name}</option>
        ))}
      </select>
    </label>
  )
}

/** An ID that repeats usually names a person or thing, so those come first. */
function likelyGroups(columns: Column[]): Column[] {
  const score = ({ type }: Column) => ['identifier', 'category', 'text'].indexOf(type)
  return columns
    .filter((column) => column.unique > 1)
    .toSorted((a, b) => (score(a) < 0 ? 9 : score(a)) - (score(b) < 0 ? 9 : score(b)))
}

/** The engine can order rows by a date, or by a number such as a year. */
function likelyTimes(columns: Column[]): Column[] {
  const times = columns.filter((column) => ['date', 'number', 'identifier'].includes(column.type))
  return times.toSorted((a, b) => Number(b.type === 'date') - Number(a.type === 'date'))
}
