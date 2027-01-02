import type { Diagnosis, Finding, Names, Test } from '../api.ts'
import { number, pValue } from '../format.ts'
import { Wide } from './basics.tsx'

const SEVERITY = {
  high: ['bg-bad', 'High severity'],
  medium: ['bg-warn', 'Medium severity'],
  low: ['bg-slate', 'Low severity'],
} as const

export default function Findings({ diagnosis, names }: { diagnosis: Diagnosis; names: Names }) {
  const { findings, symptoms, checks } = diagnosis
  return (
    <>
      <p className="mt-2 max-w-2xl text-slate">{diagnosis.note}</p>
      <ol className="mt-6 grid gap-x-6 sm:grid-flow-col sm:grid-cols-2 sm:grid-rows-4">
        {checks.map(({ check, skipped }) => {
          const found = findings.some((finding) => finding.check === check)
          const symptom = symptoms.find((one) => one.check === check)
          return (
            <li key={check} className="flex gap-3 border-t border-line py-2.5">
              <Mark kind={found ? 'problem' : symptom ? 'symptom' : skipped ? 'skipped' : 'fine'} />
              <span className="min-w-0">
                {names.checks[check].question}
                <span className="block text-sm text-slate">
                  {found && 'Problem found, see below'}
                  {symptom &&
                    `Only a symptom of: ${names.checks[symptom.caused_by].name.toLowerCase()}`}
                  {skipped && `Not checked. ${skipped}`}
                  {!found && !symptom && !skipped && 'No problem found'}
                </span>
              </span>
            </li>
          )
        })}
      </ol>
      {findings.map((finding) => (
        <Problem
          key={finding.check}
          finding={finding}
          name={names.checks[finding.check].name}
          first={finding.check === diagnosis.root_cause}
        />
      ))}
    </>
  )
}

function Mark({ kind }: { kind: 'problem' | 'symptom' | 'skipped' | 'fine' }) {
  const [look, sign] = {
    problem: ['bg-bad text-white', '!'],
    symptom: ['bg-sun', '~'],
    skipped: ['border border-slate text-slate', '–'],
    fine: ['bg-good text-white', '✓'],
  }[kind]
  return (
    <span
      aria-hidden="true"
      className={`mt-0.5 grid size-6 shrink-0 place-items-center rounded-full text-sm font-bold ${look}`}
    >
      {sign}
    </span>
  )
}

function Problem({ finding, name, first }: { finding: Finding; name: string; first: boolean }) {
  const [colour, severity] = SEVERITY[finding.severity]
  return (
    <article className="mt-10">
      <h3 className="text-lg">
        {name}
        {first && <span className="ml-3 bg-sun px-2 py-0.5 text-sm">Deal with this first</span>}
      </h3>
      <p className="mt-1 max-w-2xl">{finding.message}</p>
      <p className="mt-2 flex max-w-2xl items-baseline gap-2 text-sm">
        <i className={`size-2.5 shrink-0 rounded-full ${colour}`} />
        <span>
          <strong>{severity}.</strong> {finding.severity_measure}: {severityValue(finding)}.
          {finding.affects.length > 0 && ` It affects: ${finding.affects.join(', ')}.`}
        </span>
      </p>
      {finding.provisional && (
        <p className="mt-2 max-w-2xl text-sm">
          Treat this with care, because an earlier problem could not be fixed.
        </p>
      )}
      {finding.rows.length > 0 && (
        <p className="mt-2 max-w-2xl text-sm">
          Usually these lines of your file, with the header as line 1:{' '}
          {finding.rows.map((row) => row + 2).join(', ')}.
        </p>
      )}
      <Wide>
        <table className="mt-4 w-full min-w-xl">
          <thead>
            <tr>
              <th>Fix we tried</th>
              <th>Result of the re-test</th>
              <th>Before</th>
              <th>After</th>
            </tr>
          </thead>
          <tbody>
            {finding.remedies.map((remedy, place) => (
              <tr key={remedy.name}>
                <td className="max-w-80">
                  {place === 0 && <strong>Recommended: </strong>}
                  {remedy.description} <span className="text-slate">{remedy.effect}</span>
                </td>
                <td className="font-semibold">
                  {remedy.solved === null && 'This test cannot judge it'}
                  {remedy.solved === true && 'Problem gone'}
                  {remedy.solved === false && 'Still there'}
                </td>
                <td>{remedy.retest.length > 0 && <Tests tests={finding.tests} />}</td>
                <td>
                  <Tests tests={remedy.retest} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Wide>
    </article>
  )
}

function Tests({ tests }: { tests: Test[] }) {
  return tests.map(({ name, statistic, p_value }) => (
    <span key={name} className="block whitespace-nowrap">
      {name}: {p_value === null ? number(statistic) : pValue(p_value)}
    </span>
  ))
}

/** How much a problem matters, in the unit that suits the check. report.py does the same. */
function severityValue({ check, severity_value: value }: Finding): string {
  if (value === null) return 'too large to measure'
  return ['shape', 'spread', 'collinearity'].includes(check)
    ? `${Math.round(100 * value)}%`
    : number(value)
}
