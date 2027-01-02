import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useRef, type ReactNode } from 'react'
import { Button, Problem } from './basics.tsx'

interface Props {
  what: string
  action: () => Promise<void>
  children: ReactNode // what goes with it, and what stays
}

/** Asks first, because nothing can bring back a deleted file or run. */
export default function DeleteButton({ what, action, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const title = useId()
  const queries = useQueryClient()
  const remove = useMutation({
    mutationFn: action,
    onSuccess: () => {
      dialog.current?.close()
      refresh()
    },
  })

  function refresh() {
    queries.removeQueries({ type: 'inactive' }) // pages seen earlier may show what is now gone
    queries.invalidateQueries({ queryKey: ['datasets'] })
  }

  function closed() {
    // After an error it may still be gone. The list waits until the message has been read.
    if (remove.error) refresh()
    remove.reset()
  }

  return (
    <>
      <button
        type="button"
        aria-label={`Delete ${what}`}
        onClick={() => dialog.current?.showModal()}
        className="cursor-pointer py-1 text-sm text-slate underline decoration-1 underline-offset-4 hover:decoration-2"
      >
        Delete
      </button>
      <dialog
        ref={dialog}
        aria-labelledby={title}
        onClose={closed}
        className="m-auto w-[calc(100%-2.5rem)] max-w-md rounded-lg p-6 text-base text-ink backdrop:bg-ink/50"
      >
        <h2 id={title} className="break-words">
          Delete {what}?
        </h2>
        <p className="mt-3">{children} This cannot be undone.</p>
        <Problem error={remove.error} />
        <div className="mt-6 flex gap-3">
          <Button quiet onClick={() => dialog.current?.close()}>
            {remove.error ? 'Close' : 'Keep it'}
          </Button>
          {!remove.error && (
            <Button disabled={remove.isPending} onClick={() => remove.mutate()}>
              Delete
            </Button>
          )}
        </div>
      </dialog>
    </>
  )
}
