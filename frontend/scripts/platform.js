// What the scripts the user runs (npm run backend, the browser-test commands) do differently on Windows than on macOS
// and Linux: where a virtual environment keeps its Python, and how a child process is stopped. Each takes the platform
// as an argument, process.platform by default, so a test on one system checks both.
import { spawnSync } from 'node:child_process'
import { posix, win32 } from 'node:path'

/**
 * The Python inside `backendDir`'s .venv: `.venv\Scripts\python.exe` on Windows, `.venv/bin/python` elsewhere.
 * @param {string} backendDir
 * @param {string} [platform]
 */
export function venvPython(backendDir, platform = process.platform) {
  return platform === 'win32'
    ? win32.join(backendDir, '.venv', 'Scripts', 'python.exe')
    : posix.join(backendDir, '.venv', 'bin', 'python')
}

/**
 * Asks a child process (the backend, with uvicorn under it) to stop. On macOS and Linux with SIGTERM, which uvicorn
 * answers with its clean shutdown. Windows has no such signal: a kill there ends the one process outright, and a
 * virtual environment's python.exe can be a launcher that starts the real Python as its child, so
 * `taskkill /PID <pid> /T /F` ends the whole tree, with a plain child.kill() if taskkill fails or can't run.
 * @param {{ pid?: number, kill(signal?: NodeJS.Signals): unknown }} child
 * @param {string} [platform] a value of process.platform
 * @param {typeof spawnSync} [run]
 */
export function stopChild(child, platform = process.platform, run = spawnSync) {
  if (platform !== 'win32') {
    child.kill('SIGTERM')
    return
  }
  const ended = run('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true })
  if (ended.error || ended.status !== 0)
    child.kill()
}

/**
 * Ends this process the way the child ended, so a clean stop doesn't read as a failure. On macOS and Linux: with the
 * child's exit code, or by the same signal. On Windows there is no signal to end by, and a child stopped by stopChild
 * ends with taskkill's code 1 (or by the signal Node reports for child.kill()), so once this script was asked to stop
 * (`stopping`) it exits 0; otherwise with the child's code.
 * @param {number | null} code
 * @param {string | null} signal
 * @param {boolean} stopping whether this script was asked to stop (SIGINT or SIGTERM) before the child ended
 * @param {string} [platform] a value of process.platform
 * @param {{ pid: number, exit(code?: number | null): unknown, kill(pid: number, signal: string): unknown,
 *   removeAllListeners(event: string): unknown }} [proc]
 */
export function exitLikeChild(code, signal, stopping, platform = process.platform, proc = process) {
  if (platform === 'win32')
    proc.exit(stopping || signal ? 0 : code)
  else if (!signal)
    proc.exit(code)
  else {
    proc.removeAllListeners(signal)
    proc.kill(proc.pid, signal)
  }
}
