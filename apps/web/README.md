# apps/web - Project workspace

Next.js 15 + TypeScript client application implementing the ten workspace
areas of README section 4. `src/lib/api.ts` is the API client (bearer token in
`localStorage`), `src/components/ProjectContext.tsx` polls the project while a
job runs and signals pages to refresh. Configure `NEXT_PUBLIC_API_URL`.

```bash
npm run dev        # http://localhost:3000
npm run typecheck
npm run build
```
