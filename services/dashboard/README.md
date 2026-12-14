This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## API types

`pnpm dev` and `pnpm build` generate the API's TypeScript types first (needs `uv`, like the rest of the repo). Run `pnpm schemas` to regenerate them on their own, for example after changing an API route while `pnpm dev` is running. Import them with:

```ts
import type { components } from "@fm01/api";

type ErrorBody = components["schemas"]["ErrorBody"];
```

The generated files (`shared/schemas/openapi/`, `shared/schemas/ts/`) are gitignored.

## Environment

| Variable | Default | |
| --- | --- | --- |
| `API_URL` | `http://127.0.0.1:8000` | The fm01 API |
| `DISCORD_CLIENT_ID` | none | The Discord application, for sign-in and invites |
| `DASHBOARD_URL` | `http://localhost:3000` | This site. `<url>/auth/callback` must be a redirect URI of the application |
| `DASHBOARD_DEV_PREVIEW` | off | `1` serves fixture data without sign-in (ignored in production). Start at `/test` |

Helper tests: `node --test src/lib/__tests__/helpers.test.ts`.

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
