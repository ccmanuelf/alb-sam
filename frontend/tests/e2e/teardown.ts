import { rmSync } from 'node:fs'
import { dirname } from 'node:path'

// Removes the temporary folder playwright.config.ts made for this run's database.
export default function teardown() {
  const db = process.env.ALB_SAM_E2E_DB
  if (db && dirname(db).includes('alb-sam-e2e-'))
    rmSync(dirname(db), { recursive: true, force: true })
}
