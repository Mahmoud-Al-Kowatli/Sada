import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import openapiTS, { astToString } from 'openapi-typescript'

const python =
  process.env.SADA_PYTHON || (process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const schema = JSON.parse(
  execFileSync(
    python,
    ['-c', 'from app.main import app; import json; print(json.dumps(app.openapi(),sort_keys=True))'],
    {
      cwd: '../backend',
      encoding: 'utf8',
      env: { ...process.env, SADA_ENVIRONMENT: 'test', SADA_DATABASE_URL: 'sqlite://' },
    },
  ),
)
const text =
  '// Generated from FastAPI by npm run api:generate.\n' +
  astToString(await openapiTS(schema, { alphabetize: true, defaultNonNullable: true }))
const path = 'src/shared/api/generated.ts'
if (process.argv.includes('--check')) {
  if (readFileSync(path, 'utf8').replaceAll('\r\n', '\n') !== text)
    throw Error('API contract changed. Run npm run api:generate.')
} else {
  mkdirSync('src/shared/api', { recursive: true })
  writeFileSync(path, text)
}
console.log(
  Object.values(schema.paths).reduce((n, item) => n + Object.keys(item).length, 0),
  'API operations',
)
