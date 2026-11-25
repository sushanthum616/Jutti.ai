import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

async function signup(
  page: Page,
  name = 'Samir',
  email = 'samir@example.test',
  restaurant = 'River Kitchen',
) {
  await page
    .getByRole('button', { name: 'Create account', exact: true })
    .click();
  await page.getByLabel('Your demo name').fill(name);
  await page.getByLabel('Demo restaurant name').fill(restaurant);
  await page.getByLabel('Demo email', { exact: true }).fill(email);
  await page.getByLabel('Demo password', { exact: true }).fill('DemoOnly123');
  await page.getByLabel('Confirm demo password').fill('DemoOnly123');
  await page
    .getByRole('button', { name: 'Create demo account', exact: true })
    .click();
  await expect(page.getByLabel('Simulated verification code')).toBeVisible();
}
async function verify(page: Page) {
  const code = await page
    .getByLabel('Simulated verification code')
    .textContent();
  await page.getByLabel('Verification code', { exact: true }).fill(code!);
  await page
    .getByRole('button', { name: 'Verify demo email', exact: true })
    .click();
  await expect(
    page.getByText('Demo email verified. You can now sign in.'),
  ).toBeVisible();
}
async function signin(page: Page, email: string, password = 'DemoOnly123') {
  await page.getByLabel('Demo email', { exact: true }).fill(email);
  await page.getByLabel('Demo password', { exact: true }).fill(password);
  await page
    .getByRole('button', { name: 'Sign in to demo', exact: true })
    .click();
}

test('two fictional users verify, sign in and see their own sample profiles without service requests', async ({
  page,
}) => {
  const requests: string[] = [];
  page.on('request', (request) => {
    if (['xhr', 'fetch'].includes(request.resourceType()))
      requests.push(request.url());
  });
  await page.goto('/login');
  await page
    .getByRole('form', { name: 'Log in' })
    .getByRole('button', { name: 'Log in', exact: true })
    .click();
  await page.getByRole('link', { name: /Try the local account demo/ }).click();
  await signup(page);
  await verify(page);
  await signin(page, 'samir@example.test', 'Wrong123');
  await expect(page.getByRole('alert')).toContainText('incorrect');
  await signin(page, 'samir@example.test');
  await expect(
    page.getByRole('heading', { name: 'Welcome, Samir.' }),
  ).toBeVisible();
  await expect(page.getByText('River Kitchen', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out of demo' }).click();
  await signup(page, 'Alex', 'alex@example.test', 'Harbor Cafe');
  await verify(page);
  await signin(page, 'alex@example.test');
  await expect(
    page.getByRole('heading', { name: 'Welcome, Alex.' }),
  ).toBeVisible();
  await expect(page.getByText('Harbor Cafe', { exact: true })).toBeVisible();
  await expect(page.getByText('River Kitchen', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Sign out of demo' }).click();
  await signin(page, 'samir@example.test');
  await expect(page.getByText('River Kitchen', { exact: true })).toBeVisible();
  expect(requests).toEqual([]);
  await page.reload();
  await signin(page, 'samir@example.test');
  await expect(page.getByRole('alert')).toContainText('incorrect');
});

test('signup rejects real email domains and weak or mismatched passwords; codes expire and resend invalidates the old code', async ({
  page,
}) => {
  await page.clock.install();
  await page.goto('/account-demo');
  await page
    .getByRole('button', { name: 'Create account', exact: true })
    .click();
  await page.getByLabel('Your demo name').fill('Demo');
  await page.getByLabel('Demo restaurant name').fill('Demo Restaurant');
  await page.getByLabel('Demo email', { exact: true }).fill('demo@example.com');
  await page.getByLabel('Demo password', { exact: true }).fill('weak');
  await page.getByLabel('Confirm demo password').fill('weak');
  const submit = page.getByRole('button', {
    name: 'Create demo account',
    exact: true,
  });
  await submit.click();
  await expect(page.getByRole('alert')).toContainText('.test');
  await page
    .getByLabel('Demo email', { exact: true })
    .fill('demo@example.test');
  await submit.click();
  await expect(page.getByRole('alert')).toContainText('uppercase');
  await page.getByLabel('Demo password', { exact: true }).fill('DemoOnly123');
  await submit.click();
  await expect(page.getByRole('alert')).toContainText('do not match');
  await page.getByLabel('Confirm demo password').fill('DemoOnly123');
  await submit.click();
  const old = (await page
    .getByLabel('Simulated verification code')
    .textContent())!;
  await page.clock.fastForward(300001);
  await page.getByLabel('Verification code', { exact: true }).fill(old);
  await page
    .getByRole('button', { name: 'Verify demo email', exact: true })
    .click();
  await expect(page.getByRole('alert')).toContainText('expired');
  await page.getByRole('button', { name: 'Request a new code' }).click();
  await page.getByLabel('Verification code', { exact: true }).fill(old);
  await page
    .getByRole('button', { name: 'Verify demo email', exact: true })
    .click();
  await expect(page.getByRole('alert')).toContainText('does not match');
  await verify(page);
});

test('password reset requires a code, replaces the password and allows returning users to sign in', async ({
  page,
}) => {
  await page.goto('/account-demo');
  await signup(page);
  await verify(page);
  await page.getByRole('button', { name: 'Forgot demo password?' }).click();
  await page.getByRole('button', { name: 'Get demo reset code' }).click();
  const code = (await page
    .getByLabel('Simulated verification code')
    .textContent())!;
  await page.getByLabel('New demo password').fill('NewDemo456');
  await page.getByLabel('Confirm demo password').fill('NewDemo456');
  await page.getByLabel('Verification code', { exact: true }).fill(code);
  await page.getByRole('button', { name: 'Update demo password' }).click();
  await signin(page, 'samir@example.test');
  await expect(page.getByRole('alert')).toContainText('incorrect');
  await signin(page, 'samir@example.test', 'NewDemo456');
  await expect(
    page.getByRole('heading', { name: 'Welcome, Samir.' }),
  ).toBeVisible();
});

for (const theme of ['light', 'dark'] as const) {
  test(`account demo ${theme} forms are accessible and fit phones`, async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
    await page.goto('/account-demo');
    await expect(
      page.getByRole('heading', { name: 'Welcome back.' }),
    ).toBeVisible();
    for (const stage of ['signin', 'signup', 'verify']) {
      if (stage === 'signup')
        await page
          .getByRole('button', { name: 'Create account', exact: true })
          .click();
      if (stage === 'verify') await signup(page);
      expect(
        (
          await new AxeBuilder({ page })
            .withTags(['wcag2a', 'wcag2aa'])
            .analyze()
        ).violations,
      ).toEqual([]);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: test.info().outputPath(`account-${stage}-${theme}.png`),
        fullPage: true,
      });
    }
  });
}

test('unverified users cannot enter the workspace and duplicate signup preserves the original account', async ({
  page,
}) => {
  await page.goto('/account-demo');
  await signup(page);
  await page.getByRole('button', { name: 'Back to demo sign in' }).click();
  await signin(page, 'samir@example.test');
  await expect(
    page.getByRole('heading', { name: 'Check your demo code.' }),
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Sign out of demo' }),
  ).toHaveCount(0);
  await verify(page);
  await page
    .getByRole('button', { name: 'Create account', exact: true })
    .click();
  await page.getByLabel('Your demo name').fill('Replacement');
  await page.getByLabel('Demo restaurant name').fill('Replacement Restaurant');
  await page.getByLabel('Demo password', { exact: true }).fill('Different123');
  await page.getByLabel('Confirm demo password').fill('Different123');
  await page
    .getByRole('button', { name: 'Create demo account', exact: true })
    .click();
  await expect(page.getByRole('alert')).toContainText('already exists');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await signin(page, 'samir@example.test');
  await expect(
    page.getByRole('heading', { name: 'Welcome, Samir.' }),
  ).toBeVisible();
});
