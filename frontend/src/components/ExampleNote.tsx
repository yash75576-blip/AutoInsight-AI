import type { Example } from '../api.ts'

/** What is known about an example, so that the user can judge what the app says about it. */
export default function ExampleNote({ example }: { example: Example | null }) {
  if (!example) return null
  return (
    <aside className="mt-6 max-w-3xl rounded-lg bg-soft p-5">
      <p>
        <strong>This is an example:</strong> {example.about}
      </p>
      <p className="mt-2">
        <strong>What is known:</strong> {example.truth}
      </p>
      <p className="mt-2 text-sm text-slate">
        Source:{' '}
        <a href={example.url} target="_blank" rel="noreferrer">
          {example.source}
        </a>
        . Licence: {example.licence}.
      </p>
    </aside>
  )
}
