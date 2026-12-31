import type { FileProblem, Operator, Skill } from '@/lib/api'
import type { GradeRow, OperatorRow } from '@/lib/staffing'

// What the page shows of the balance file (backend/app/balance_file.py): the backend writes it and checks it when it
// is loaded back; the page names the downloaded file, words the backend's refusals and takes back the rows it restores.

type Translate = (key: string, values?: Record<string, unknown>) => string

/** One line for each problem the backend named in a balance file. */
export function fileProblemText(problem: FileProblem, t: Translate): string {
  return t(`balanceFile.problem.${problem.reason}`, {
    field: problem.field,
    value: problem.value ?? '',
    key: problem.key ?? '',
    version: problem.version ?? '',
    openKey: problem.open_key ?? '',
    openVersion: problem.open_version ?? '',
    mb: problem.limit_mb ?? '',
    limit: problem.limit ?? '',
  })
}

/** The operator and grade rows a restored balance file gives the page. */
export function restoredRows(skill: Skill): { operators: OperatorRow[], grades: GradeRow[] } {
  return {
    operators: skill.operators.map((op: Operator) => ({ name: op.name, rate: op.rate_pct ?? '', station: op.station, grades: { ...op.grades } })),
    grades: skill.grades.map(grade => ({ name: grade.name, pct: grade.pct ?? '' })),
  }
}

/** The name a downloaded balance file is saved under. */
export function balanceFileName(key: string, version: number): string {
  return `balance-${key}-v${version}.json`
}
