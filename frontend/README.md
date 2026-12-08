# Velora frontend

The web app for Velora: sign-in, Settings, starting runs, answering the agents' questions, reading the generated documents, and the delivery plan and task board.

To get started, see the [root README](../README.md). This page covers working on the frontend.

## Stack

- React 19, Vite 6, TypeScript
- Tailwind CSS v4 + [shadcn/ui](https://ui.shadcn.com/) (Radix primitives)
- Redux Toolkit + RTK Query for state and API calls, React Router v6
- react-markdown + Mermaid to render the generated documents
- Vitest + Testing Library for tests

## Environment

Set the value in `.env`:

| Variable | Value |
|---|---|
| `VITE_API_BASE_URL` | Required. The backend's address, e.g. `http://localhost:8000` |

These values are built into the bundle at build time: rebuild after changing them.

The app calls the backend directly, with no dev proxy: the sign-in cookie is scoped to `/v1/auth`, so a prefixed path such as `/api/v1/auth` would never send it. Open the app on the same host name as in `VITE_API_BASE_URL` (`localhost` for both, not `127.0.0.1` for one), or the cookie is dropped and every reload signs you out.

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Start the dev server at `http://localhost:5173` |
| `npm run build` | Type-check and build to `dist/` |
| `npm run preview` | Serve the built `dist/` locally |
| `npm run test` | Run the tests once |
| `npm run test:watch` | Run the tests in watch mode |
| `npm run lint` | Lint with ESLint |
| `npm run format` | Format with Prettier |
| `npm run typecheck` | Type-check without building |

## Project layout

```
src/
├── api/          # RTK Query API slices and the base query (adds the access token, refreshes and retries on 401)
├── components/   # Shared components; ui/ holds the shadcn/ui components
├── constants/    # App-wide constants
├── features/     # One folder per area: auth, start, projects, runs, questions, specs, delivery, settings, setup
├── hooks/        # Shared hooks
├── lib/          # Small helpers (dates, downloads, attachments…)
├── routes/       # Routes and path helpers
├── services/     # authService: sign-in, the in-memory access token and its refresh
├── store/        # Redux store and slices
├── test/         # Test setup and helpers
└── types/        # Shared types, including the API types
```

## Troubleshooting

**`Bus error (core dumped)` from Vite:** `node_modules` was likely installed for a different architecture (e.g. copied from Windows into WSL). Delete `node_modules` and `package-lock.json`, then run `npm install` again.
