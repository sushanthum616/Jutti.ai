# Local account interaction demo — October 27, 2026

Entry: `/login` → **Try the local account demo**, or `/account-demo`.
This is a user-authorized local simulation, not production authentication.

## Walkthrough

1. Choose Create account. Enter a fictional name, restaurant and email such as
   `samir@example.test`. Only `.test` domains are accepted.
2. Choose an unused demo-only password: 8–128 characters, including uppercase,
   lowercase and a number; confirm it exactly. Do not reuse a real password.
3. Enter the simulated six-digit code displayed on screen. It expires after five
   minutes. Requesting a new code invalidates the previous one. No email is sent.
4. Sign in with those demo details. The sample workspace shows that profile's
   name, restaurant and verified demo email. Its order count is explicitly illustrative.
5. Sign out, create a second account, and switch between them to demonstrate
   profile separation. Duplicate emails cannot replace existing demo accounts.
6. Forgot demo password requests a simulated reset code and requires a new matching
   password. The old password stops working after reset.

## Boundaries

Accounts and challenges exist only in component memory. Leaving this page or
reloading discards them. There is no local/session storage, cookie, token, API
request, backend user, email delivery or database mutation. Only a demo digest is
retained for password comparison in memory; this is not a production password
storage design. The UI explicitly describes these limits and requires fictional
emails. Client-side profile separation is not an authorization boundary.

The existing shared dashboard demo remains separate and is not personalized by
this flow. Real backend routes remain governed by their existing readiness status;
this demo neither protects nor grants access to them. Production login remains
disabled pending Cognito configuration, HTTP authentication, provisioning and
restaurant authorization. The demo password rule is not a newly approved Cognito
password policy. Signup here does not approve public production registration.

## Validation

TypeScript, ESLint, formatting, production build and 351 existing unit tests passed
before main synchronization. Browser tests exercise multiple users, invalid
credentials, fictional email restrictions, password rules, matching confirmation,
code expiry/resend, reset, reload clearing, no service requests and light/dark
accessibility. Final browser counts and synchronization checks are recorded in the
PR. A loading-screen contrast issue found during checks was corrected using the
existing action/foreground theme tokens.

After synchronization with main `7fcb8fd`, all 361 unit tests, typecheck, lint,
formatting and build passed. All 22 selected desktop/mobile browser checks passed,
including duplicate signup and unverified-login rejection. Inspected previews:
[desktop signup](evidence/account-demo/signup-light.png) and
[mobile sign-in](evidence/account-demo/signin-mobile-dark.png).
The newly merged live Orders link is grouped under Live Operations.
