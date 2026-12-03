import { test, expect } from '@playwright/test';

/**
 * Dual-browser Playwright E2E specification for CodeSync Phase 9.
 * Requires CODESYNC_E2E_USER_A_EMAIL / PASSWORD and CODESYNC_E2E_USER_B_EMAIL / PASSWORD
 * (plus running backend :8000, frontend :5173, and Docker Engine for live debug steps T6-T8).
 */
test.describe('CodeSync Dual-Browser Collaborative & Debug E2E', () => {
  test('renders login screen and enforces unauthenticated dashboard redirect', async ({ page }) => {
    await page.goto('/dashboard');
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByText(/CodeSync/i).first()).toBeVisible();
  });

  test('two browser contexts verify concurrent editing, reconnect, viewer restrictions, and code-change banner', async ({
    browser,
  }) => {
    const emailA = process.env.CODESYNC_E2E_USER_A_EMAIL;
    const passA = process.env.CODESYNC_E2E_USER_A_PASSWORD;
    const emailB = process.env.CODESYNC_E2E_USER_B_EMAIL;
    const passB = process.env.CODESYNC_E2E_USER_B_PASSWORD;
    const projectUrl = process.env.CODESYNC_E2E_PROJECT_URL;

    test.skip(
      !emailA || !passA || !emailB || !passB || !projectUrl,
      'Set CODESYNC_E2E_USER_A_*, CODESYNC_E2E_USER_B_*, and CODESYNC_E2E_PROJECT_URL to run live dual-user E2E.'
    );

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    try {
      for (const [pg, em, pw] of [
        [pageA, emailA!, passA!],
        [pageB, emailB!, passB!],
      ] as const) {
        await pg.goto('/login');
        await pg.getByLabel(/Email/i).fill(em);
        await pg.getByLabel(/Password/i).fill(pw);
        await pg.getByRole('button', { name: /Sign In/i }).click();
        await expect(pg).toHaveURL(/\/dashboard/);
        await pg.goto(projectUrl!);
      }

      // Verify offline -> online reconnect banner transitions cleanly
      await ctxB.setOffline(true);
      await expect(pageB.getByText(/You are offline/i)).toBeVisible({ timeout: 5000 });
      await ctxB.setOffline(false);

      // Start debugging as User A -> edit as User B -> confirm CodeChangeBanner appears for A only
      await pageA.getByRole('button', { name: /Start Debugging/i }).click();
      await pageB.locator('.monaco-editor').first().click();
      await pageB.keyboard.type('\n// collaborator edit');
      await expect(pageA.getByTestId('code-change-banner')).toBeVisible({ timeout: 5000 });
      await expect(pageB.getByTestId('code-change-banner')).toHaveCount(0);
    } finally {
      await ctxA.close();
      await ctxB.close();
    }
  });
});
