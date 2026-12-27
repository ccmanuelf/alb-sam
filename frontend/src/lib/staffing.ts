import type { Balance, DroppedGrade, Grade, Operator, Skill, SkillProblem } from '@/lib/api'
import type { Formula, FormulaWords, Quantity } from '@/lib/formula'
import { add, divide, formula, larger, multiply, quantity, roundUp } from '@/lib/formula'
import { readInput } from '@/lib/takt'

// What the page keeps of skill, crews and machines, and what it shows of the backend's answer for them
// (backend/app/staffing.py). The page holds the operators and the grade list while it is open and sends them with the
// stations; the backend checks them and works every figure out. Nothing is kept.

type Translate = (key: string, values?: Record<string, unknown>) => string

/** An operator as the page's fields hold it: the rate as typed. */
export interface OperatorRow {
  name: string
  rate: string | number
  station: number | null
  grades: Record<string, string>
}

/** A grade as the page's fields hold it: the percent as typed. */
export interface GradeRow {
  name: string
  pct: string | number
}

/** The grade list as the backend answered it, as rows to edit. */
export function gradeRows(grades: Grade[]): GradeRow[] {
  return grades.map(grade => ({ name: grade.name, pct: grade.pct ?? '' }))
}

/** What the page sends: a blank or anything that is not a number goes as null, refused as blank, never read as 0. */
export function skillRequest(grades: GradeRow[], operators: OperatorRow[]): Skill {
  return {
    grades: grades.map(grade => ({ name: grade.name, pct: readInput(grade.pct) })),
    operators: operators.map(op => ({ name: op.name, rate_pct: readInput(op.rate), station: op.station, grades: { ...op.grades } })),
  }
}

/**
 * After the stations change (a proposal or a move), every station with no operator gets one: first each operator left
 * with no station, in list order, then a new operator at 100%, named by `nameFor` with the next number no operator's
 * name uses. Each operator first takes the station the backend gave it. The answer's operators are in the order of
 * `sent`, the rows as they were when the request went out, so a row is matched to its answer as the same row, or else
 * by its name (names are unique, or the backend refuses them), never by its place in the list: a row added or removed
 * while the request was out cannot take another row's station. A row the answer does not name (added since) has no
 * station. An operator the user takes off every station later stays off: this runs only when the stations change.
 */
export function staffed(rows: OperatorRow[], sent: OperatorRow[], answered: Operator[], stations: number, nameFor: (n: number) => string): OperatorRow[] {
  const byName = new Map(answered.map(op => [op.name.trim(), op]))
  const answerOf = (row: OperatorRow) => {
    const i = sent.indexOf(row)
    return i >= 0 && answered[i] ? answered[i] : byName.get(row.name.trim())
  }
  const next = rows.map(row => ({ ...row, grades: { ...row.grades }, station: answerOf(row)?.station ?? null }))
  const held = new Set(next.map(row => row.station).filter(station => station !== null))
  let number = 1
  for (let station = 1; station <= stations; station += 1) {
    if (held.has(station))
      continue
    const idle = next.find(row => row.station === null)
    if (idle) {
      idle.station = station
      continue
    }
    while (next.some(row => row.name.trim() === nameFor(number)))
      number += 1
    next.push({ name: nameFor(number), rate: 100, station, grades: {} })
  }
  return next
}

/**
 * The rows with one more operator at 100%, at `station` (null for none), named by `nameFor` with the first number from
 * one past the list's length that no operator's name uses. A station may have several operators, working in parallel.
 */
export function withOperator(rows: OperatorRow[], station: number | null, nameFor: (n: number) => string): OperatorRow[] {
  let n = rows.length + 1
  while (rows.some(row => row.name.trim() === nameFor(n)))
    n += 1
  return [...rows, { name: nameFor(n), rate: 100, station, grades: {} }]
}

/** The rows without the grades the backend dropped (each matched by the operator's name, its step and its grade). */
export function withoutDropped(rows: OperatorRow[], dropped: DroppedGrade[]): OperatorRow[] {
  return rows.map((row) => {
    const grades = { ...row.grades }
    for (const item of dropped) {
      if (item.operator === row.name.trim() && grades[item.op_id] === item.grade)
        delete grades[item.op_id]
    }
    return { ...row, grades }
  })
}

/** One plain line for each grade the backend dropped. */
export function droppedText(dropped: DroppedGrade[], t: Translate): string[] {
  return dropped.map(item => t('staffing.droppedGrade', { name: item.operator, grade: item.grade, step: item.op_id }))
}

/**
 * A grade renamed or removed from the list: every mark that used its old name is cleared, unless another row of the
 * list still has that name. Gives the rows and the marks cleared, as operator name and step.
 */
export function clearGrade(rows: OperatorRow[], grades: GradeRow[], name: string): { rows: OperatorRow[], cleared: { name: string, step: string }[] } {
  const cleared: { name: string, step: string }[] = []
  if (!name || grades.some(grade => grade.name === name))
    return { rows, cleared }
  const next = rows.map((row) => {
    const marks = Object.entries(row.grades)
    if (!marks.some(([, grade]) => grade === name))
      return row
    for (const [step, grade] of marks) {
      if (grade === name)
        cleared.push({ name: row.name, step })
    }
    return { ...row, grades: Object.fromEntries(marks.filter(([, grade]) => grade !== name)) }
  })
  return { rows: cleared.length ? next : rows, cleared }
}

/** The plain line for marks cleared because their grade was renamed or removed. */
export function clearedText(grade: string, cleared: { name: string, step: string }[], t: Translate): string {
  return t('staffing.clearedGrade', { grade, marks: cleared.map(mark => t('staffing.mark', mark)).join(', ') })
}

/** One line for each problem the backend named in the operators or the grade list. */
export function skillProblemText(problem: SkillProblem, t: Translate): string {
  const who = problem.name ?? t(`staffing.${problem.field}N`, { n: problem.index })
  return t(`staffing.problem.${problem.field}.${problem.input}.${problem.reason}`, {
    who,
    step: problem.op_id ?? '',
    grade: problem.grade ?? '',
  })
}

/** A quantity whose number is shown as the backend's figure: every digit, or rounded half up to 2 decimals. */
export function figure(label: string, text: string): Quantity {
  return { ...quantity(label, Number(text)), text }
}

/** A formula whose result is the backend's figure. */
export function backed(name: string, term: Parameters<typeof formula>[1], text: string, unit: string | undefined, words: FormulaWords): Formula {
  const built = formula(name, term, undefined, unit, words)
  return { ...built, result: figure(name, text), values: [...built.values.slice(0, -1), { type: 'number', text }] }
}

export interface StaffingStep {
  title: string
  result: string
  formulas: Formula[]
}

/**
 * The math view for skill, crews and machines: for each station, each step's time for each of its operators, the
 * station's time for each, its output and cycle when it has parallel operators, and its people; for each machine type, its time per piece, the machines needed and the whole machines. Every
 * group is bracketed and each long formula is split into named steps; each result is the backend's figure.
 */
export function staffingMath(balance: Balance, t: Translate, words: FormulaWords): StaffingStep[] {
  const min = t('takt.unit')
  const steps = new Map(balance.steps.map(step => [step.op_id, step]))
  const sixty = quantity(t('capacity.math.sixty'), 60)
  const output = new Map(balance.capacity.stations.map(station => [station.number, station.per_hour]))
  const stations = balance.stations.map((station) => {
    const several = station.operators.length > 1
    // Each operator's step times and station time; with parallel operators each label names its operator.
    const times = station.operators.flatMap((operator) => {
      const name = operator.name ?? t('staffing.math.unnamed')
      const perStep = operator.steps_operator.map((line) => {
        const pct = line.grade ? t('staffing.math.gradePct', { grade: line.grade }) : t('staffing.math.ratePct')
        return backed(
          several ? t('staffing.math.stepTimeFor', { step: line.op_id, name }) : t('staffing.math.stepTime', { step: line.op_id }),
          divide(figure(t('staffing.math.allowed', { step: line.op_id }), steps.get(line.op_id)!.allowed_min), divide(figure(pct, line.pct), quantity(t('takt.math.hundred'), 100))),
          line.operator_min,
          min,
          words,
        )
      })
      const label = several ? t('staffing.math.stationTimeFor', { n: station.number, name }) : t('staffing.math.stationTime', { n: station.number })
      const total = perStep.length > 1 ? backed(label, add(...perStep.map(f => f.result)), operator.operator_min, min, words) : null
      return { formulas: [...perStep, ...(total ? [total] : [])], result: total ? total.result : figure(label, operator.operator_min) }
    })
    // Parallel operators: the station's output is the sum of each one's, and its cycle 60 ÷ that output.
    const perHour = output.get(station.number)
    const cycle = several && perHour
      ? (() => {
          const made = backed(t('capacity.math.stationOutput', { n: station.number }), add(...times.map(time => divide(sixty, time.result))), perHour, undefined, words)
          return [made, backed(t('staffing.math.cycle', { n: station.number }), divide(sixty, made.result), station.cycle_min, min, words)]
        })()
      : []
    const crews = station.op_ids.map(id => quantity(t('staffing.math.crew', { step: id }), steps.get(id)!.crew_size))
    const crew = crews.length > 1 ? larger(...crews) : { kind: 'quantity' as const, quantity: crews[0]! }
    // With parallel operators, the largest crew is a named step of its own, then multiplied by the operators.
    const largest = several
      ? backed(t('staffing.math.largestCrew', { n: station.number }), crew, String(Math.max(...station.op_ids.map(id => steps.get(id)!.crew_size))), undefined, words)
      : null
    const people = backed(
      t('staffing.math.people', { n: station.number }),
      largest ? multiply(quantity(t('staffing.math.operators', { n: station.number }), station.operators.length), largest.result) : crew,
      String(station.people),
      undefined,
      words,
    )
    return {
      title: t('balance.station', { n: station.number }),
      result: t('staffing.math.stationResult', { value: station.cycle_min, people: station.people }),
      formulas: [...times.flatMap(time => time.formulas), ...cycle, ...(largest ? [largest] : []), people],
    }
  })
  const inputs = balance.machine_inputs
  const machines = balance.machines.map((machine) => {
    const piece = backed(t('staffing.math.piece', { tool: machine.machine_tool }), add(figure(t('staffing.math.allowedOf'), machine.allowed_min), figure(t('staffing.math.runOf'), machine.run_min)), machine.piece_min, min, words)
    const needed = backed(
      t('staffing.math.needed', { tool: machine.machine_tool }),
      divide(multiply(piece.result, figure(t('takt.field.demand_pieces'), inputs.demand_pieces)), multiply(figure(t('takt.math.available'), inputs.available_min), figure(t('takt.math.efficiency'), inputs.efficiency))),
      machine.needed,
      undefined,
      words,
    )
    const whole = backed(t('staffing.math.whole', { tool: machine.machine_tool }), roundUp(needed.result), String(machine.whole), undefined, words)
    return {
      title: machine.machine_tool,
      result: t('staffing.math.machineResult', { value: machine.needed, whole: machine.whole }),
      formulas: [piece, needed, whole],
    }
  })
  return [...stations, ...machines]
}
