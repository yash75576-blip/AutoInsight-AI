import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type DragEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, upload, type DatasetSummary, type Run } from '../api.ts'
import { Button, Loading, Problem, Section } from '../components/basics.tsx'
import DeleteButton from '../components/DeleteButton.tsx'
import { plural, when } from '../format.ts'

const MAX_MB = 50

const STATES: Record<Run['state'], string> = {
  working: 'running',
  questions: 'needs your answer',
  finished: 'finished',
  stopped: 'stopped',
}

export default function HomePage() {
  const datasets = useQuery({ queryKey: ['datasets'], queryFn: api.datasets })
  return (
    <>
      <h1>Check your data before you trust a model</h1>
      <p className="mt-3 max-w-2xl text-slate">
        Upload a table and choose a column to predict. You get a fair comparison of four models, and
        the problems in the data that would make them misleading.
      </p>
      <UploadBox />
      {datasets.data?.length !== 0 && (
        <Section title="Your files">
          {!datasets.data && <Loading error={datasets.error} />}
          <ul>
            {datasets.data?.map((dataset) => (
              <FileAndRuns key={dataset.id} dataset={dataset} />
            ))}
          </ul>
        </Section>
      )}
      <Examples />
    </>
  )
}

function FileAndRuns({ dataset }: { dataset: DatasetSummary }) {
  const { id, filename, runs } = dataset
  return (
    <li className="border-b border-line py-4">
      <div className="flex items-baseline justify-between gap-6">
        <p className="min-w-0 break-words">
          <Link to={`/datasets/${id}`} className="mr-3 font-semibold">
            {filename}
          </Link>
          <span className="text-sm text-slate">
            {plural(dataset.n_rows, 'row')}, {plural(dataset.n_columns, 'column')}, added{' '}
            {when(dataset.uploaded_at)}
          </span>
        </p>
        <DeleteButton what={filename} action={() => api.deleteDataset(id)}>
          The app's copy of the file is deleted
          {runs.length > 0 && `, and ${plural(runs.length, 'run')} with it`}.
        </DeleteButton>
      </div>
      {runs.map((run) => (
        <div key={run.id} className="flex items-baseline justify-between gap-6 text-sm">
          <p className="min-w-0 break-words">
            <Link to={`/runs/${run.id}`} className="mr-3">
              Predicting {run.target}
            </Link>
            <span className="text-slate">
              {STATES[run.state]}, started {when(run.created_at)}
            </span>
          </p>
          <DeleteButton
            what={`the run that predicts ${run.target}`}
            action={() => api.deleteRun(run.id)}
          >
            It was started {when(run.created_at)}. Its scores, findings and report are deleted, and{' '}
            {filename} stays.
          </DeleteButton>
        </div>
      ))}
    </li>
  )
}

/** Each of these starts a real run. Nothing that the app then says is prepared. */
function Examples() {
  const navigate = useNavigate()
  const { data, error } = useQuery({ queryKey: ['examples'], queryFn: api.examples })
  const start = useMutation({
    mutationFn: api.tryExample,
    onSuccess: (run) => navigate(`/runs/${run.id}`),
  })
  return (
    <Section title="No file at hand? Try an example">
      <p className="mt-1 max-w-2xl text-slate">
        Real public data, each with a different problem for the app to find.
      </p>
      <Problem error={error ?? start.error} />
      <ul className="mt-5 grid gap-4 md:grid-cols-3">
        {data?.map(({ slug, title, about, problem }) => (
          <li key={slug} className="flex flex-col items-start rounded-lg bg-soft p-5">
            <h3 id={slug}>{title}</h3>
            <p className="mt-2 text-sm text-slate">{about}</p>
            <p className="mt-3 mb-5 text-sm">
              <strong>The problem:</strong> {problem}
            </p>
            <div className="mt-auto">
              <Button
                aria-describedby={slug}
                disabled={start.isPending}
                onClick={() => start.mutate(slug)}
              >
                {start.isPending && start.variables === slug ? 'Starting' : 'Try this example'}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function UploadBox() {
  const navigate = useNavigate()
  const [share, setShare] = useState<number | null>(null) // null when nothing is being sent
  const [error, setError] = useState<Error | null>(null)
  const [over, setOver] = useState(false)

  async function send(file: File | undefined) {
    if (!file || share !== null) return
    setError(null)
    if (file.size > MAX_MB * 1024 * 1024) {
      return setError(new Error(`This file is larger than the limit of ${MAX_MB} MB.`))
    }
    setShare(0)
    try {
      const { id } = await upload(file, setShare)
      navigate(`/datasets/${id}`)
    } catch (problem) {
      setError(problem as Error)
      setShare(null)
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    send(event.dataTransfer.files[0])
  }

  return (
    <>
      <label
        onDragOver={(event) => {
          event.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`mt-8 flex min-h-56 cursor-pointer flex-col items-center justify-center rounded-lg p-8 text-center outline-data focus-within:outline-2 focus-within:outline-offset-2 ${over ? 'bg-ink text-white' : 'bg-sun hover:bg-sun/85'}`}
      >
        <input
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          disabled={share !== null}
          onChange={(event) => {
            send(event.target.files?.[0])
            event.target.value = '' // so that the same file can be chosen again
          }}
        />
        <span className="text-xl font-bold" role="status">
          {share === null && 'Choose a CSV file, or drop it here'}
          {share !== null && share < 1 && `Sending the file: ${Math.round(share * 100)}%`}
          {share === 1 && 'Reading the file and describing every column'}
        </span>
        <span className="mt-2">
          {share === 1
            ? 'A large file can take half a minute.'
            : `Up to ${MAX_MB} MB or 200,000 rows. The file stays on this computer.`}
        </span>
      </label>
      <Problem error={error} />
    </>
  )
}
