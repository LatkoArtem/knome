/* The server from backend/, started in the browser: Python and the Kuzu database, both built for WebAssembly.
   bridge.py names everything that is replaced here. */
import bridge from './bridge.py?raw'
import requirements from '../../../backend/requirements.txt?raw'

const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/pyc/'
const KUZU = 'https://cdn.jsdelivr.net/npm/kuzu-wasm@0.11.3/sync/index.js'
const sources = import.meta.glob(['../../../backend/**/*.py', '!**/tests/**'], { query: '?raw', import: 'default', eager: true })

/* One query. The rows travel as JSON text: that is faster than a proxy for every value */
function database(kuzu) {
  const connection = new kuzu.Connection(new kuzu.Database(':memory:'))
  const prepared = new Map()
  return (text, params) => {
    if (!prepared.has(text)) prepared.set(text, connection.prepare(text))
    const result = connection.execute(prepared.get(text), JSON.parse(params))
    if (!result.isSuccess()) throw new Error(result.getErrorMessage())
    const rows = []
    while (result.hasNext()) rows.push(result.getNext())
    result.close()
    return JSON.stringify(rows, (_, value) => (typeof value === 'bigint' ? Number(value) : value))
  }
}

/* What the entrance page shows while the server starts: 1 Python and the database, 2 the app, 3 it is ready */
const at = (step) => postMessage({ step })

async function start() {
  const wanted = /^(pyjwt|python-dotenv|email-validator)==/
  const [{ loadPyodide }, { default: kuzu }] = await Promise.all([
    import(/* @vite-ignore */ `${PYODIDE}pyodide.mjs`),
    import(/* @vite-ignore */ KUZU),
  ])
  const [python] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE, packages: ['fastapi', 'httpx', 'bcrypt', 'micropip'] }),
    kuzu.init(),
  ])
  at(2)
  python.globals.set('wanted', python.toPy(requirements.split(/\r?\n/).filter((line) => wanted.test(line))))
  await python.runPythonAsync('import micropip; await micropip.install(wanted)')
  for (const [path, text] of Object.entries(sources)) {
    const file = `/app/${path.split('/backend/')[1]}`
    python.FS.mkdirTree(file.slice(0, file.lastIndexOf('/')))
    python.FS.writeFile(file, text)
  }
  python.FS.writeFile('/app/bridge.py', bridge)
  python.registerJsModule('browser', { query: database(kuzu), send: (id, message) => postMessage({ id, message }) })
  const app = await python.runPythonAsync("import os, sys; os.chdir('/app'); sys.path.insert(0, '/app'); import bridge; bridge")
  at(3)
  return app
}

let server
onmessage = async ({ data: { id, method, path, headers, body, socket } }) => {
  let app
  try {
    app = await (server ??= start())
  } catch (error) {
    postMessage({ step: 0, error: String(error) })
    return
  }
  try {
    if (socket) { app.socket(id, path, body); return }
    const reply = await app.call(method, path, JSON.stringify(headers), body ?? '')
    const [status, type, bytes] = reply.toJs()
    reply.destroy()
    const content = new Uint8Array(bytes).buffer
    postMessage({ id, status, type, content }, [content])
  } catch (error) {
    postMessage({ id, error: String(error) })
  }
}
