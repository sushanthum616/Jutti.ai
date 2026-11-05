# Cinematic landing component — November 5, 2026

Implemented the user-supplied `cinematic-landing-hero.tsx` in
`frontend/src/components/ui/`. The phone hardware, depth card, sheen, reveal,
count-up, floating badges, pointer tilt and GSAP scroll sequence are retained.
Content is adapted to RestroPilot: illustrative saved rice/chickpea/tomato stock,
restaurant messaging and real `/dashboard/demo` and `/login` links. No recovery
claims, native app-store listing, authentication success or live data is invented.
The decorative ring is not a stock safety threshold.

## Project setup

Existing components live in `frontend/src/components`; shared application styles
remain in `frontend/src/app/styles.css`. `src/components/ui` now holds the reusable
cinematic primitive. This directory is a shadcn convention, not a React requirement;
it keeps imported UI primitives separate from feature/API code. `components.json`
records that path and the `@/*` alias. TypeScript was already configured.

Installed dependencies: `gsap`, `clsx`, `tailwind-merge`, plus development packages
`tailwindcss` and `@tailwindcss/vite`. A fresh checkout needs only `npm ci` in
`frontend`. Vite runs the Tailwind plugin; `src/app/tailwind.css` imports theme and
utilities without Preflight to preserve the existing application's base styles.
`src/lib/utils.ts` supplies the component's `cn` helper. No shadcn CLI reset is
needed: the configuration and aliases are already supplied. Future primitives
can be added from `frontend` with `npx shadcn@latest add <component>` after reviewing
its changes. Do not rerun initialization over the existing styles blindly.

Official setup references:
- https://tailwindcss.com/docs/installation/using-vite
- https://gsap.com/docs/v3/GSAP/gsap.matchMedia()/

## Accessibility and integration changes

One semantic h1 replaces the template's two h1 elements. Mobile and reduced-motion
users get a fully visible static sequence with working links. Animated desktop
uses a shorter 3,500px scroll range; responsive GSAP context cleanup removes pin
spacers on navigation or media-query changes. Pointer updates use animation-frame
throttling and cleanup. The scene remains restaurant-focused; photography from
the earlier hero is not used by this component.

The local public demo does not prove live Cognito, database or agent integration.
Those existing acceptance/configuration gates remain separate.

## Lower landing sections

The approved cinematic hero remains unchanged. The plain feature rows below it
were replaced with three visual cards: an illustrative sales receipt, saved-stock
bars and an Assistant evidence preview. A restaurant photograph accompanies the
benefits section, followed by a deep-blue closing CTA. All data previews are
labeled sample; the photo source is recorded in the visual reference notes.

The full browser regression run passed 80 tests after Tailwind/GSAP integration.
438 unit/component tests, build, lint and formatting passed. All 12 final lower-page
responsive/accessibility checks passed; refreshed desktop/mobile screenshots were
visually inspected.
