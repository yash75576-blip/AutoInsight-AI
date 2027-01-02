import { useQuery } from '@tanstack/react-query'
import { useState, type DragEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, upload, type Run } from '../api.ts'
import { Loading, Problem, Section } from '../components/basics.tsx'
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
              <li key={dataset.id} className="border-b border-line py-4">
                <Link to={`/datasets/${dataset.id}`} className="font-semibold">
                  {dataset.filename}
                </Link>
                <span className="ml-3 text-sm text-slate">
                  {plural(dataset.n_rows, 'row')}, {plural(dataset.n_columns, 'column')}, uploaded{' '}
                  {when(dataset.uploaded_at)}
                </span>
                {dataset.runs.map((run) => (
                  <p key={run.id} className="mt-1 text-sm">
                    <Link to={`/runs/${run.id}`}>Predicting {run.target}</Link>
                    <span className="ml-3 text-slate">
                      {STATES[run.state]}, started {when(run.created_at)}
                    </span>
                  </p>
                ))}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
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
