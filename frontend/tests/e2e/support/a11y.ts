import { expect, type Locator, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

/**
 * Wait until every finite CSS/Web animation has finished. The JUTTI.AI screens fade
 * text in; axe measures colour contrast on the element as painted, so a half-faded
 * subtitle reads as a contrast failure that no user ever sees. Infinite animations
 * (spinners, thinking dots) never finish, so they are ignored.
 */
export async function settleAnimations(page: Page): Promise<void> {
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (animation) =>
          animation.playState !== 'running' ||
          animation.effect?.getTiming().iterations === Infinity,
      ),
  );
}

/** WCAG 2 A + AA axe scan of the settled page; fails with the full violation list. */
export async function expectNoA11yViolations(page: Page): Promise<void> {
  await settleAnimations(page);
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .analyze();
  expect(violations).toEqual([]);
}

/** The page never scrolls sideways (phones and tablets included). */
export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}

/**
 * The submit control of a form. The sign-in card has a "Log in | Sign up" switch whose
 * "Log in" tab has the same accessible name as the submit button.
 */
export function submitButton(form: Locator): Locator {
  return form.locator('button[type="submit"]');
}
