import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
test('chat history restores separate conversations and clears on reload', async ({
  page,
  isMobile,
}) => {
  test.skip(
    isMobile,
    'On phones the history is a sheet behind the header button',
  );
  await page.goto('/assistant');
  await expect(
    page.getByRole('textbox', { name: 'Message JUTTI.AI' }),
  ).toBeVisible();
  await expect(
    page.getByRole('heading', { name: /What do you want to know\?/ }),
  ).toBeInViewport();
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze())
      .violations,
  ).toEqual([]);
  await page.screenshot({
    path: test.info().outputPath('assistant-empty.png'),
    fullPage: true,
  });
  await page
    .getByRole('button', { name: 'Which ingredients are running low?' })
    .click();
  await expect(page.getByText('8 kg on hand', { exact: true })).toBeVisible();
  const history = page.getByRole('complementary', { name: 'Chat history' });
  await history.getByRole('button', { name: 'New chat', exact: true }).click();
  await expect(page.getByText('8 kg on hand', { exact: true })).toHaveCount(0);
  await page
    .getByRole('button', { name: 'How is profit looking this week?' })
    .click();
  await expect(
    history.getByRole('button', { name: 'How is profit looking this week?' }),
  ).toBeVisible();
  await history
    .getByRole('button', { name: 'Which ingredients are running low?' })
    .click();
  await expect(page.getByText('8 kg on hand', { exact: true })).toBeVisible();
  await page.reload();
  await expect(
    history.getByRole('button', { name: 'Which ingredients are running low?' }),
  ).toHaveCount(0);
  await expect(
    page.getByRole('heading', { name: /What do you want to know\?/ }),
  ).toBeVisible();
});
