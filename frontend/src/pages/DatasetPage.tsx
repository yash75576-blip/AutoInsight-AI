import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { api, type Column, type Profile } from '../api.ts'
import { Button, Loading, Section, Wide } from '../components/basics.tsx'
import ExampleNote from '../components/ExampleNote.tsx'
import TypeSelect from '../components/TypeSelect.tsx'
import { count, number, plural } from '../format.ts'

const SHOWN_AT_FIRST = 60 // a file can have thousands of columns

export default function DatasetPage() {
  const id = useParams().id!
  const navigate = useNavigate()
  const { data: profile, error } = useQuery({
    queryKey: ['dataset', id],
    queryFn: () => api.dataset(id),
  })
  if (!profile) return <Loading error={error} />
  return (
    <>
      <h1 className="break-words">{profile.filename}</h1>
      <p className="mt-2 text-slate">
        {plural(profile.n_rows, 'row')} and {plural(profile.n_columns, 'column')}
      </p>
      <ExampleNote example={profile.example} />
      <div className="mt-6">
        <Button onClick={() => navigate(`/datasets/${id}/setup`)}>Choose what to predict</Button>
      </div>
      <Warnings id={id} profile={profile} />
      <Columns id={id} columns={profile.columns} />
      <Preview id={id} />
    </>
  )
}

function Warnings({ id, profile }: { id: string; profile: Profile }) {
  const [all, setAll] = useState(false)
  if (!profile.warnings.length) {
    return (
      <Section title="Worth checking">
        <p className="mt-3">Nothing stands out in this file.</p>
      </Section>
    )
  }
  const shown = all ? profile.warnings : profile.warnings.slice(0, SHOWN_AT_FIRST)
  return (
    <Section title="Worth checking">
      <ul className="mt-3">
        {shown.map((warning) => {
          const column = profile.columns.find((one) => one.name === warning.column)
          return (
            <li
              key={`${warning.code} ${warning.column}`}
              className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-line py-3"
            >
              <span className="max-w-2xl min-w-0 break-words">
                {column && !warning.message.startsWith(column.name) && (
                  <strong>{column.name}: </strong>
                )}
                {warning.message}
              </span>
              {column && warning.code === 'possible_code' && (
                <TypeSelect datasetId={id} column={column} />
              )}
            </li>
          )
        })}
      </ul>
      <ShowAll total={profile.warnings.length} all={all} onClick={() => setAll(true)} />
    </Section>
  )
}

function Columns({ id, columns }: { id: string; columns: Column[] }) {
  const [all, setAll] = useState(false)
  return (
    <Section title="Columns">
      <p className="mt-1 mb-3 max-w-2xl text-slate">
        The types are our guesses. Change any that are wrong, because they decide how a column is
        used.
      </p>
      <Wide>
        <table className="w-full min-w-3xl">
          <thead>
            <tr>
              <th>Column</th>
              <th>Type</th>
              <th>Missing</th>
              <th>Different values</th>
              <th>What is in it</th>
            </tr>
          </thead>
          <tbody>
            {(all ? columns : columns.slice(0, SHOWN_AT_FIRST)).map((column) => (
              <tr key={column.name}>
                <td className="max-w-56 font-semibold break-words">{column.name}</td>
                <td className="w-56">
                  <TypeSelect datasetId={id} column={column} />
                  <p className="mt-1 text-slate">{column.reason}</p>
                </td>
                <td className="tabular-nums">
                  {column.missing ? `${number(column.missing_percent)}%` : 'None'}
                </td>
                <td className="tabular-nums">{count(column.unique)}</td>
                <td className="max-w-72 break-words">{describe(column)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Wide>
      <ShowAll total={columns.length} all={all} onClick={() => setAll(true)} />
    </Section>
  )
}

function ShowAll({ total, all, onClick }: { total: number; all: boolean; onClick: () => void }) {
  if (all || total <= SHOWN_AT_FIRST) return null
  return (
    <div className="mt-4">
      <Button quiet onClick={onClick}>
        Show all {count(total)}
      </Button>
    </div>
  )
}

function describe({ stats, date_range, top_values }: Column): string {
  if (stats) {
    return `${number(stats.min)} to ${number(stats.max)}, average ${number(stats.mean)}, middle ${number(stats.median)}`
  }
  if (date_range) return `${date_range.min} to ${date_range.max}`
  if (top_values) {
    const first = top_values.slice(0, 3).map(({ value, count: n }) => `${value} (${count(n)})`)
    return first.join(', ') + (top_values.length > 3 ? ' and more' : '')
  }
  return 'Not used for training'
}

function Preview({ id }: { id: string }) {
  const { data, error } = useQuery({ queryKey: ['preview', id], queryFn: () => api.preview(id) })
  if (!data) return <Loading error={error} />
  const columns = data.columns.slice(0, SHOWN_AT_FIRST)
  return (
    <Section title="First rows">
      <p className="mt-1 mb-3 text-slate">
        The first {plural(data.rows.length, 'row')}, exactly as written in the file
        {columns.length < data.columns.length && `, for the first ${columns.length} columns`}.
      </p>
      <Wide tall>
        <table>
          <thead>
            <tr>
              {columns.map((name) => (
                <th key={name}>{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, line) => (
              <tr key={line}>
                {columns.map((name, place) => (
                  <td key={name} className="max-w-64 truncate">
                    {row[place] ?? <span className="text-slate">empty</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Wide>
    </Section>
  )
}
