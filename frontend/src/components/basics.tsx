import type { ButtonHTMLAttributes, ReactNode } from 'react'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { quiet?: boolean }

export function Button({ quiet, ...props }: ButtonProps) {
  const look = quiet ? 'border border-slate/50 hover:bg-soft' : 'bg-ink text-white hover:bg-ink/85'
  return (
    <button
      type="button"
      {...props}
      className={`min-h-11 cursor-pointer rounded px-4 font-semibold disabled:cursor-default disabled:opacity-40 ${look}`}
    />
  )
}

/** Something went wrong, in the words the server sent. */
export function Problem({ error }: { error: Error | null }) {
  if (!error) return null
  return (
    <p role="alert" className="my-4 max-w-2xl border-l-4 border-bad bg-bad/5 px-4 py-3">
      {error.message}
    </p>
  )
}

export function Loading({ error }: { error: Error | null }) {
  return error ? <Problem error={error} /> : <p className="text-slate">Loading…</p>
}

/** Wide tables scroll inside their own box, so the page never scrolls sideways. */
export function Wide({ tall, children }: { tall?: boolean; children: ReactNode }) {
  return <div className={`overflow-auto text-sm ${tall ? 'max-h-120' : ''}`}>{children}</div>
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-12 border-t-2 border-ink pt-4">
      <h2>{title}</h2>
      {children}
    </section>
  )
}
