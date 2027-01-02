import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, type Column, type ColumnType } from '../api.ts'

const TYPES: Record<ColumnType, string> = {
  number: 'Number',
  category: 'Category',
  boolean: 'Yes or no',
  date: 'Date',
  text: 'Text',
  identifier: 'ID',
}

/** Lets the user correct our guess. The new profile then replaces the old one on the page. */
export default function TypeSelect({ datasetId, column }: { datasetId: string; column: Column }) {
  const queries = useQueryClient()
  const change = useMutation({
    mutationFn: (type: ColumnType) => api.changeType(datasetId, column.name, type),
    onSuccess: (profile) => queries.setQueryData(['dataset', datasetId], profile),
  })
  return (
    <>
      <select
        aria-label={`Type of ${column.name}`}
        value={change.isPending ? change.variables : column.type}
        disabled={change.isPending}
        onChange={(event) => change.mutate(event.target.value as ColumnType)}
      >
        {Object.entries(TYPES).map(([type, name]) => (
          <option key={type} value={type}>
            {name}
          </option>
        ))}
      </select>
      {change.error && <p className="text-bad">{change.error.message}</p>}
    </>
  )
}
