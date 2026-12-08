---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
  - "**/*.ts"
  - "**/*.js"
---
# React / Vite

- Respect `.gitignore` / `.cursorignore` (see global rules): never read, search, or edit ignored paths such as `node_modules/`, `dist/`, `build/`, `.vite/`, `coverage/`, or `.env*`.

## Structure
- UI components: `src/components/`
- Pages/routes: `src/pages/`
- Hooks (state, side effects, logic): `src/hooks/`
- API calls: `src/api/` (if the project already uses `src/services/`, follow it)

## Components
- Keep components mostly presentational. Move data fetching, side effects, and non-trivial state into custom hooks.
- Trivial local UI state (toggles, open/closed, controlled inputs) is fine inside a component.
- Prefer TypeScript for new files when the project uses it.
- **Typing:** `"strict": true` in `tsconfig.json`; never `any` (use `unknown` and narrow it), enforced by eslint `@typescript-eslint/no-explicit-any`; type every export and every component's props explicitly. `scripts/test/lint.sh` runs `tsc --noEmit` and eslint.

## Reuse
- Prefer existing UI primitives and installed libraries (e.g. TanStack Query, Axios, Zod, date-fns) over custom wrappers.
- Server state goes through the project's data-fetching library, not ad-hoc `useEffect` + `fetch`.

## Dates & Times (UTC; format rules in global CLAUDE.md)
- Reuse a single shared helper module (e.g. `src/utils/datetime.ts`); never call `toLocaleString()` or format dates inline in components.
```ts
export const utcStamp = (d = new Date()) => d.toISOString();                                   // 2026-12-05T18:49:12.345Z
export const utcCompact = (d = new Date()) => d.toISOString().slice(0, 23).replace(/\D/g, ''); // 20261205184912345
export const parseUtc = (s: string) => {                                                        // rejects values without a zone
  if (!/(Z|[+-]\d{2}:\d{2})$/.test(s)) throw new Error(`Timestamp without zone: ${s}`);
  return new Date(s);
};
```
- If date-fns-tz is installed: `formatInTimeZone(d, 'UTC', "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'")`.

## Testing
- Use the project's test stack (typically Vitest + React Testing Library). Test behaviour, not implementation details.
