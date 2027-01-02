import { defineConfig } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const address = 'http://127.0.0.1:8010'

// Starts the real app, with the built pages and an empty data folder. Run `npm run build` first.
export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  expect: { timeout: 60_000 }, // training takes a while
  use: { baseURL: address },
  webServer: {
    command: 'uv run python -m autoinsight --no-browser --port 8010',
    cwd: '../backend',
    env: { AUTOINSIGHT_VAR: mkdtempSync(join(tmpdir(), 'autoinsight-')) },
    url: `${address}/api/health`,
    timeout: 60_000,
  },
})
