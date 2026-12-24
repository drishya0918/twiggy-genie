# apps/web: the Genie web app

Next.js and Tailwind CSS. `npm ci`, copy `.env.example` to `.env.local`, then `npm run dev`.

Vercel builds this folder: a merge to main publishes the site, and pull requests get a preview.

- `lib/api.ts`: session, token refresh and typed errors
- `components/food-needs.tsx`: the limits the server enforces on every dish

Product facts are in `/PRODUCT.md`, and the design direction in `/.impeccable/surfaces`.
