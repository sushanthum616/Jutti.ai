import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
test('chat history restores separate conversations and clears on reload', async ({
  page,
}) => {
  await page.goto('/assistant');
  await expect(
    page.getByRole('textbox', { name: 'Your question' }),
  ).toBeVisible();
  await expect(
    page.getByRole('heading', { name: 'What would you like to check?' }),
  ).toBeInViewport();
  const showHistory = page.getByRole('button', { name: 'Show chat history' });
  if (await showHistory.isVisible()) await showHistory.click();
  await page.getByRole('button', { name: 'Hide chat history' }).click();
  await expect(
    page.getByRole('complementary', { name: 'Chat history' }),
  ).toHaveCount(0);
  await expect(
    page.getByRole('textbox', { name: 'Your question' }),
  ).toBeInViewport();
  expect(
    (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze())
      .violations,
  ).toEqual([]);
  await page.screenshot({
    path: test.info().outputPath('assistant-empty.png'),
    fullPage: true,
  });
  await page.getByRole('button', { name: 'Check your stock' }).click();
  await expect(page.getByText('8 kg on hand', { exact: true })).toBeVisible();
  await showHistory.click();
  await page.getByRole('button', { name: '+ New chat', exact: true }).click();
  await expect(page.getByText('8 kg on hand', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Understand your finances' }).click();
  const history = page.getByRole('complementary', { name: 'Chat history' });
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
    page.getByRole('heading', { name: 'What would you like to check?' }),
  ).toBeVisible();
});
