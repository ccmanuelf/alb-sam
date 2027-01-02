// npm run backend: starts the backend on BACKEND_PORT, from ports.js. It serves the built page, so run `npm run build`
// first. The README's Run section and the browser tests both start it this way.
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { readPorts } from '../ports.js'
import { exitLikeChild, stopChild, venvPython } from './platform.js'

const backend = fileURLToPath(new URL('../../backend/', import.meta.url))
const { backend: port } = readPorts()
// Follows the Sequence builder's frontend/scripts/backend.js (main 621b14c); its SEQUENCE_BUILDER_HOST is ALB_SAM_HOST here.
// The address the backend listens on: 127.0.0.1, this machine only, unless ALB_SAM_HOST names another, to share a
// team install over the network (0.0.0.0 for every address of this machine). In solo mode the backend still answers
// only this machine, at localhost on its own port (backend/app/gate.py), so another host serves other machines nothing
// until an Admin turns team mode on. Shared, it needs https in front: see the README's "Install, run and test".
// The public demo (ALB_SAM_DEMO=1, backend/app/demo.py) answers every machine, each visitor on a private copy.
const host = process.env.ALB_SAM_HOST || '127.0.0.1'
if (process.env.ALB_SAM_DEMO === '1') {
  console.log(`Listening on ${host}:${port} as the public demo: it answers any machine, each visitor on a private copy `
    + 'that is not kept.')
}
else if (!['127.0.0.1', 'localhost', '::1'].includes(host)) {
  console.log(`Listening on ${host}: in solo mode the app still answers only this machine, at http://localhost:${port}. `
    + 'Turn team mode on to share it, behind https (see the README).')
}

const server = spawn(
  venvPython(backend),
  ['-m', 'uvicorn', '--factory', 'app.main:create_app', '--host', host, '--port', String(port)],
  { cwd: backend, stdio: 'inherit' },
)

server.on('error', (error) => {
  console.error(`Could not start the backend: ${error.message}. See the README's Install section.`)
  process.exit(1)
})

// Whether this script was asked to stop (SIGINT or SIGTERM) before the backend ended: on Windows the script then exits
// 0, however the backend ended (scripts/platform.js, exitLikeChild).
let stopping = false

// Ctrl-C in a terminal reaches the backend too, and it stops by itself. A SIGINT sent to this process alone (kill -INT,
// or a tool that stops only its own child) does not, so if the backend is still running a moment later, ask it to
// stop. With SIGTERM, not SIGINT: a second SIGINT makes uvicorn skip its clean shutdown. On Windows, where Node
// reports Ctrl-C as SIGINT too, a backend still running then is stopped with taskkill (scripts/platform.js, stopChild).
process.on('SIGINT', () => {
  stopping = true
  setTimeout(() => {
    if (server.exitCode === null && server.signalCode === null)
      stopChild(server)
  }, 500)
})
// A plain kill reaches only this process, so pass it on. Windows never sends SIGTERM; listening for it there is
// allowed and does nothing.
process.on('SIGTERM', () => {
  stopping = true
  stopChild(server)
})

// Exit the way the backend did (scripts/platform.js, exitLikeChild).
server.on('exit', (code, signal) => exitLikeChild(code, signal, stopping))
