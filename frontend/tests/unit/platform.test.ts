// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { exitLikeChild, stopChild, venvPython } from '../../scripts/platform.js'

// scripts/platform.js, for both platforms the SPEC names (macOS and Windows) and for Linux, where CI and the demo run,
// checked here on whichever system runs the tests.

describe('venvPython', () => {
  it('is .venv/bin/python on macOS and Linux', () => {
    expect(venvPython('/home/me/alb-sam/backend/', 'darwin')).toBe('/home/me/alb-sam/backend/.venv/bin/python')
    expect(venvPython('/home/me/alb-sam/backend/', 'linux')).toBe('/home/me/alb-sam/backend/.venv/bin/python')
  })

  it('is .venv\\Scripts\\python.exe on Windows', () => {
    expect(venvPython('C:\\Users\\me\\alb-sam\\backend\\', 'win32'))
      .toBe('C:\\Users\\me\\alb-sam\\backend\\.venv\\Scripts\\python.exe')
  })
})

function fakeChild() {
  const calls: unknown[][] = []
  return { calls, pid: 4321, kill: (...args: unknown[]) => calls.push(args) }
}

describe('stopChild', () => {
  it('sends SIGTERM on macOS and Linux, so uvicorn shuts down cleanly, and runs nothing else', () => {
    for (const platform of ['darwin', 'linux']) {
      const child = fakeChild()
      stopChild(child, platform, (() => { throw new Error('taskkill is for Windows only') }) as never)
      expect(child.calls, platform).toEqual([['SIGTERM']])
    }
  })

  it('ends the whole tree with taskkill /PID <pid> /T /F on Windows', () => {
    const child = fakeChild()
    const ran: unknown[][] = []
    stopChild(child, 'win32', ((...args: unknown[]) => {
      ran.push(args)
      return { status: 0 }
    }) as never)
    expect(ran).toEqual([['taskkill', ['/PID', '4321', '/T', '/F'], { stdio: 'ignore', windowsHide: true }]])
    expect(child.calls).toEqual([])
  })

  it('falls back to a plain kill() on Windows when taskkill fails or can\'t run', () => {
    for (const answer of [{ status: 128 }, { status: null, error: new Error('spawn taskkill ENOENT') }]) {
      const child = fakeChild()
      stopChild(child, 'win32', (() => answer) as never)
      expect(child.calls).toEqual([[]])
    }
  })
})

function fakeProcess() {
  const calls: unknown[][] = []
  return {
    calls,
    pid: 4321,
    exit: (...args: unknown[]) => calls.push(['exit', ...args]),
    kill: (...args: unknown[]) => calls.push(['kill', ...args]),
    removeAllListeners: (...args: unknown[]) => calls.push(['removeAllListeners', ...args]),
  }
}

describe('exitLikeChild', () => {
  it('exits with the child\'s own code when no stop was asked for, on every platform', () => {
    for (const platform of ['darwin', 'linux', 'win32']) {
      const proc = fakeProcess()
      exitLikeChild(3, null, false, platform, proc)
      expect(proc.calls, platform).toEqual([['exit', 3]])
    }
  })

  it('on macOS and Linux exits with the child\'s code after a requested stop too', () => {
    const proc = fakeProcess()
    exitLikeChild(0, null, true, 'linux', proc)
    expect(proc.calls).toEqual([['exit', 0]])
  })

  it('ends by the child\'s signal on macOS and Linux, its own listener for it removed first', () => {
    for (const stopping of [false, true]) {
      const proc = fakeProcess()
      exitLikeChild(null, 'SIGTERM', stopping, 'linux', proc)
      expect(proc.calls).toEqual([['removeAllListeners', 'SIGTERM'], ['kill', 4321, 'SIGTERM']])
    }
  })

  it('exits 0 on Windows after a requested stop, whatever code taskkill left the child with', () => {
    for (const [code, signal] of [[1, null], [null, 'SIGTERM'], [0, null]] as const) {
      const proc = fakeProcess()
      exitLikeChild(code, signal, true, 'win32', proc)
      expect(proc.calls).toEqual([['exit', 0]])
    }
  })

  it('exits 0 on Windows when the child ended by a signal, which only stopChild\'s fallback gives there', () => {
    const proc = fakeProcess()
    exitLikeChild(null, 'SIGTERM', false, 'win32', proc)
    expect(proc.calls).toEqual([['exit', 0]])
  })
})
