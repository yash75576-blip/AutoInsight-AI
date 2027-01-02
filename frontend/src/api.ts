// Every request to the Python side, and the shape of every answer.
// docs/profile-format.md and docs/run-format.md explain what the fields mean.

export type ColumnType = 'number' | 'category' | 'boolean' | 'date' | 'text' | 'identifier'
export type Task = 'regression' | 'classification'
export type Split = 'random' | 'group' | 'time'

export interface Column {
  name: string
  type: ColumnType
  guessed_type: ColumnType
  reason: string
  missing: number
  missing_percent: number
  unique: number
  stats: Record<'mean' | 'median' | 'std' | 'min' | 'max' | 'skew', number | null> | null
  date_range: { min: string; max: string } | null
  top_values: { value: string; count: number }[] | null
}

export interface Warning {
  code: string
  column: string | null
  message: string
}

/** A ready-made file, and what is known about it. */
export interface Example {
  slug: string
  title: string
  about: string
  problem: string
  truth: string
  source: string
  url: string
  licence: string
}

export interface Profile {
  dataset_id: number
  example: Example | null
  filename: string
  n_rows: number
  n_columns: number
  duplicate_rows: number
  columns: Column[]
  warnings: Warning[]
}

export interface Job {
  id: number
  kind: 'check' | 'train' | 'open_test'
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  stage: 'checking' | 'training' | 'diagnosing' | 'saving'
  step: string
  done: number
  total: number
  ahead: number
  waited: number
  cancelling: boolean
  seconds: number | null
  error: { code: string; message: string } | null
}

export interface Suspect {
  column: string
  metric: string
  score: number
  question: string
}

export interface Run {
  id: number
  dataset_id: number
  filename: string
  target: string
  task: Task
  state: 'working' | 'questions' | 'finished' | 'stopped'
  suspects: Suspect[] | null
  choices: NewRun
  example: Example | null
  created_at: number
  worker: boolean
  job: Job
}

export interface DatasetSummary {
  id: number
  filename: string
  n_rows: number
  n_columns: number
  uploaded_at: number
  runs: Run[]
}

export interface NewRun {
  target: string
  task: Task
  split: Split
  split_column: string | null
  leave_out: string[]
  n_folds: number
}

export type Scores = Record<string, number | null>

export interface ModelRow {
  model: string
  average: Scores
  spread: Scores
  training_average: Scores
  folds: Scores[]
}

export interface Test {
  name: string
  statistic: number | null
  p_value: number | null
}

export interface Remedy {
  name: string
  description: string
  retest: Test[]
  solved: boolean | null
  effect: string
}

export interface Finding {
  check: string
  step: number
  message: string
  tests: Test[]
  severity: 'low' | 'medium' | 'high'
  severity_measure: string
  severity_value: number | null
  affects: string[]
  columns: string[]
  remedies: Remedy[]
  rows: number[]
  provisional: boolean
}

export interface Diagnosis {
  root_cause: string | null
  findings: Finding[]
  symptoms: { check: string; caused_by: string; message: string }[]
  checks: { check: string; step: number; tests: Test[]; skipped: string | null }[]
  note: string
}

export interface RunResults {
  settings: { target: string; task: Task; leave_out: string[]; n_folds: number }
  inputs: string[]
  rows: Record<'development' | 'test' | 'without_target' | 'without_time', number>
  split: Split
  main_metric: string
  lower_is_better: boolean
  leaderboard: ModelRow[]
  leakage_suspects: Suspect[]
  diagnosis: Diagnosis | null
  no_diagnosis: { code: string; message: string } | null
}

export interface Names {
  models: Record<string, string>
  metrics: Record<string, { name: string; help: string }>
  checks: Record<string, { name: string; question: string }>
  splits: Record<Split, string>
}

export interface Opening {
  model: string
  opened_at: string
  scores: Scores
}

export interface Results {
  summary: string[]
  results: RunResults
  test_set: { openings: Opening[] } | null
  names: Names
}

const NO_SERVER = 'The app is not answering. Check that it is still running.'

function messageFrom(body: unknown, status: number): string {
  const message = (body as { message?: unknown } | null)?.message
  return typeof message === 'string' ? message : `Something went wrong (error ${status}).`
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    throw new Error(NO_SERVER)
  })
  const answer = await response.json().catch(() => null)
  if (!response.ok) throw new Error(messageFrom(answer, response.status))
  return answer as T
}

export const api = {
  examples: () => call<Example[]>('GET', '/examples'),
  tryExample: (slug: string) => call<Run>('POST', `/examples/${slug}`),
  datasets: () => call<DatasetSummary[]>('GET', '/datasets'),
  dataset: (id: string) => call<Profile>('GET', `/datasets/${id}`),
  deleteDataset: (id: number) => call<void>('DELETE', `/datasets/${id}`),
  preview: (id: string) =>
    call<{ columns: string[]; rows: (string | null)[][] }>('GET', `/datasets/${id}/preview`),
  changeType: (id: string, column: string, type: ColumnType) =>
    call<Profile>('PATCH', `/datasets/${id}/columns`, { column, type }),
  suggestTask: (id: string, target: string) =>
    call<{ task: Task; reason: string }>(
      'GET',
      `/datasets/${id}/task?target=${encodeURIComponent(target)}`,
    ),
  startRun: (id: string, run: NewRun) => call<Run>('POST', `/datasets/${id}/runs`, run),
  run: (id: string) => call<Run>('GET', `/runs/${id}`),
  deleteRun: (id: number) => call<void>('DELETE', `/runs/${id}`),
  answer: (id: string, known: Record<string, boolean>) =>
    call<Run>('POST', `/runs/${id}/answers`, { known }),
  cancel: (id: string) => call<Run>('POST', `/runs/${id}/cancel`),
  retry: (id: string) => call<Run>('POST', `/runs/${id}/retry`),
  openTestSet: (id: string, model: string, again: boolean) =>
    call<Run>('POST', `/runs/${id}/test-set`, { model, again }),
  results: (id: string) => call<Results>('GET', `/runs/${id}/results`),
}

/** fetch cannot report how much has been sent, so this uses the older XMLHttpRequest. */
export function upload(file: File, onProgress: (share: number) => void): Promise<{ id: number }> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', `/api/datasets?filename=${encodeURIComponent(file.name)}`)
    request.setRequestHeader('Content-Type', 'text/csv')
    request.responseType = 'json'
    request.upload.onprogress = (event) => onProgress(event.loaded / event.total)
    request.onerror = () => reject(new Error(NO_SERVER))
    request.onload = () =>
      request.status === 201
        ? resolve(request.response)
        : reject(new Error(messageFrom(request.response, request.status)))
    request.send(file)
  })
}

export const isActive = (job: Job) => job.status === 'queued' || job.status === 'running'
