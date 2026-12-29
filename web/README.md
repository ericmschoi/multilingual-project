# Web interface

Next.js app for recording a voice, dubbing a file, editing sentences and comparing results. The browser only talks to this app and to the local API. Fonts are packaged with the app.

| Command | Does |
| --- | --- |
| `npm run dev` | Starts it on http://127.0.0.1:3000 (`PORT` changes the port, `API_URL` the API address) |
| `npm run build && npm start` | Production build. `API_URL` is fixed at build time |
| `npm run lint`, `npm run typecheck`, `npm test` | Static checks and unit tests |
| `npm run e2e` | Builds the app and runs the Playwright tests against the API with tone generators |
| `npm run api:types` | Generates `src/api/schema.d.ts` after `api/openapi.json` changed; `api:check` verifies it |

The end-to-end tests need `uv`, `ffmpeg` and a browser (`npx playwright install chromium`, or set `CHROMIUM_PATH`). They use ports 3100 and 8100 and the folder `data/e2e`, so a running app is not touched. They leave a build in `.next` that points to port 8100; build again before `npm start`.

## Structure

- `src/api`: generated types, a request function checked against them, and data hooks with polling
- `src/lib`: logic without React where possible: A/B player, length indicator, stress marks, metrics
- `src/components`: screens and controls. Colors, type and spacing are tokens in `src/app/globals.css`

The original voice is drawn in ink and the dub in jade. In the speech melody, height is pitch and thickness is loudness.
