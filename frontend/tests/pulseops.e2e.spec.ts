import { expect, test } from '@playwright/test';

test.describe('PulseOps End-to-End Platform Workflow', () => {
  test('authenticates, inspects telemetry, runs simulation, investigates RCA, and resolves incident', async ({
    page,
  }) => {
    // 1. Login & Authentication (invalid credentials check first)
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'Sign in to PulseOps' })).toBeVisible();

    await page.getByPlaceholder('engineer@pulseops.io').fill('engineer@pulseops.io');
    await page.getByPlaceholder('••••••••').fill('WrongPassword!');
    await page.getByRole('button', { name: 'Sign In' }).click();
    await expect(page.getByText('Invalid email or password.')).toBeVisible();

    // Valid login using 1-click Engineer demo button
    await page.getByRole('button', { name: 'Engineer' }).click();
    const loginPromise = page.waitForResponse(
      (resp) => resp.url().includes('/api/v1/auth/login') && resp.status() === 200
    );
    await page.getByRole('button', { name: 'Sign In' }).click();
    await loginPromise;

    // 2. Overview Dashboard rendering & real metrics
    await expect(page.getByRole('heading', { name: 'Operations Overview' })).toBeVisible();
    await expect(page.getByText('Monitored Services', { exact: true })).toBeVisible();
    await expect(page.getByText('Service Health Status')).toBeVisible();
    await expect(page.getByText('Payment Service', { exact: true }).first()).toBeVisible();

    // 3. Service Monitoring
    await page.getByRole('link', { name: 'Services' }).click();
    await expect(page.getByRole('heading', { name: 'Service Monitoring' })).toBeVisible();
    await page.getByRole('button', { name: /Payment Service/i }).click();
    await expect(page.getByText('Latency Percentiles (ms)')).toBeVisible();

    // 4. Dependency Graph rendering
    await page.getByRole('link', { name: 'Dependency Map' }).click();
    await expect(page.getByRole('heading', { name: 'Service Dependency Map' })).toBeVisible();
    await expect(page.locator('.react-flow__node')).toHaveCount(5);
    await page.locator('.react-flow__node', { hasText: 'Payment Service' }).click();
    await expect(page.getByText('P95 Latency')).toBeVisible();

    // 5. Simulation Lab: Start Payment Service Failure
    await page.getByRole('link', { name: 'Simulation Lab' }).click();
    await expect(page.getByRole('heading', { name: 'Failure Simulation Lab' })).toBeVisible();

    const startSimResponse = page.waitForResponse(
      (resp) => resp.url().includes('/api/v1/simulations/start') && resp.status() === 201
    );
    await page.getByRole('button', { name: 'Start Simulation' }).click();
    await startSimResponse;

    await expect(page.getByRole('button', { name: 'Stop' }).first()).toBeVisible();

    // Stop simulation cleanly so normal dev data recovers
    const stopSimResponse = page.waitForResponse(
      (resp) => resp.url().includes('/stop') && resp.status() === 200
    );
    await page.getByRole('button', { name: 'Stop' }).first().click();
    await stopSimResponse;

    // 6. Detection & Incident Center
    await page.getByRole('link', { name: 'Incident Center' }).click();
    await expect(page.getByRole('heading', { name: 'Incident Center' })).toBeVisible();
    const firstIncidentLink = page.locator('a[href^="/incidents/"]').first();
    await expect(firstIncidentLink).toBeVisible();
    await firstIncidentLink.click();

    // 7. Incident Details, RCA & Lifecycle Resolution
    await expect(page.getByText('Lifecycle & Assignment')).toBeVisible();
    await expect(page.getByText('Activity Timeline')).toBeVisible();

    // Add investigation note
    await page.getByPlaceholder('Add investigation findings or mitigation steps...').fill(
      'Playwright E2E verified Payment Service failure correlation and RCA.'
    );
    const commentPromise = page.waitForResponse(
      (resp) => resp.url().includes('/comments') && resp.status() === 201
    );
    await page.getByRole('button', { name: 'Add Note' }).click();
    await commentPromise;
    await expect(
      page.getByText('Playwright E2E verified Payment Service failure correlation and RCA.').last()
    ).toBeVisible();

    // Check Root Cause Analysis view
    await page.getByRole('link', { name: 'Root Cause Analysis' }).click();
    await expect(page.getByRole('heading', { name: 'Root Cause Investigation' })).toBeVisible();
    await expect(page.getByText('Ranked Root Cause Candidates')).toBeVisible();

    // Return to Incident Center & resolve the incident
    await page.getByRole('link', { name: 'Incident Center' }).click();
    await page.locator('a[href^="/incidents/"]').first().click();
    await page.getByPlaceholder('Root cause fix and verification...').fill(
      'Resolved after stopping simulation and verifying recovery.'
    );
    const resolvePromise = page.waitForResponse(
      (resp) => resp.url().includes('/api/v1/incidents/') && resp.request().method() === 'PATCH'
    );
    await page.getByRole('button', { name: 'Resolve Incident' }).click();
    await resolvePromise;
    await expect(
      page.getByText('Resolution Notes: Resolved after stopping simulation and verifying recovery.')
    ).toBeVisible();
  });
});
