import { expect, test } from "@playwright/test";

import type { Page } from "@playwright/test";

const SHOTS = process.env.SHOTS; // folder for README screenshots, when set

async function shot(page: Page, name: string) {
  if (!SHOTS) return;
  await page.waitForTimeout(800); // let colour transitions finish
  await page.screenshot({ path: `${SHOTS}/${name}` });
}

test("recorded run replays the catch, the fix, the approval and the void", async ({
  page,
}) => {
  await page.goto("/?step=1&replay=./replays/fernhill-run.json");
  await expect(page.getByText("REPLAY", { exact: true })).toBeVisible();
  const timeline = page.getByLabel("Timeline");

  // Pause on the send-back: the planted mistake is caught by the rule checks.
  await page.getByText("Sent back to owner (rework loop 1)").click();
  await expect(timeline).toHaveValue("5");
  await expect(page.getByText("send back: REQ-04")).toBeVisible();
  await expect(page.getByText("$0.0135").first()).toBeVisible();
  await shot(page, "1-send-back.png");

  await page.getByText("scope-checker", { exact: true }).click();
  await expect(
    page.getByText("UNTRACED_REQUIREMENT", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Rule checks only: no model call."),
  ).toBeVisible();
  await shot(page, "2-checker-details.png");
  await page.keyboard.press("Escape");

  await page.getByText("Approved by Smith Mohanty").click();
  await expect(page.getByText("APPROVED", { exact: true })).toBeVisible();
  await expect(page.getByText("$0.0326").first()).toBeVisible();
  await shot(page, "3-approved.png");

  await page.getByText(/^Approval VOID/).click();
  await expect(page.getByText("APPROVAL VOID", { exact: true })).toBeVisible();
  await expect(page.getByText("changed: scope.json")).toBeVisible();
  await expect(page.getByText("chain OK")).toBeVisible();
  await shot(page, "4-void.png");

  // Replay mode never offers decisions.
  await expect(page.getByRole("button", { name: "Approve", exact: true })).toHaveCount(0);
});
