import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { Run } from './api.ts'

/** Send something to the server that answers with the run, and show that answer. */
export function useRunAction<T = void>(run: Run, action: (id: string, value: T) => Promise<Run>) {
  const queries = useQueryClient()
  const id = String(run.id)
  return useMutation({
    mutationFn: (value: T) => action(id, value),
    onSuccess: (fresh) => queries.setQueryData(['run', id], fresh),
  })
}
