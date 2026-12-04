import { expect, test, type Page } from "@playwright/test";
import { createOrOpenCase, rerunInvestigation, signIn } from "./helpers";

/**
 * The har-pdf-v2 demo (docs/pilot/supplier-format.md, section 6): one Harbor invoice is read
 * and its next question cites the line it rests on; invoices that cannot be read reliably stop
 * and say why. It needs the stack reading the synthetic supplier-format export with outbound
 * writes disabled, under the demo tenant's own policy (furniture-ap@v2), so it runs only when
 * asked: OPSBRIDGE_FORMAT_DEMO=1 npx playwright test e2e/supplier-format.spec.ts
 * With OPSBRIDGE_FORMAT_SCREENSHOTS=<dir>, each case's page is saved there.
 */
test.skip(!process.env.OPSBRIDGE_FORMAT_DEMO, "needs the supplier-format demo export (docs/pilot/supplier-format.md)");

async function investigated(page: Page, invoice: string): Promise<void> {
  await signIn(page, "furn-investigator");
  await createOrOpenCase(page, invoice);
  await rerunInvestigation(page, "rules_only");
}

async function saved(page: Page, name: string): Promise<void> {
  const dir = process.env.OPSBRIDGE_FORMAT_SCREENSHOTS;
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, fullPage: true });
}

test("a har-pdf-v2 invoice is read, and its next question cites the invoice line", async ({ page }) => {
  await investigated(page, "HOS-9717");
  await expect(page.locator(".investigation > .facts")).toContainText("discrepancies found");
  const next = page.locator(".state", { hasText: "Recommended next step" });
  await expect(next).toContainText("create_supplier_message_draft");
  await expect(next).toContainText("supplier-relations");
  const price = page.locator(".finding", { hasText: "above the PO price" });
  await expect(price).toContainText("231");
  // The cited values: the invoice's unit price on its own line, and the order's.
  await expect(
    price.getByRole("button", { name: /pdf:page=1;line=8\s*, open evidence for invoice_line\.unit_price/ }),
  ).toBeVisible();
  await expect(price.getByRole("button", { name: /open evidence for po_line\.unit_price/ })).toBeVisible();
  // Not printed by the layout: the pack's own stated value, cited as such.
  await expect(
    price.getByRole("button", { name: /pack:default\s*, open evidence for invoice_line\.discount_amount/ }),
  ).toBeVisible();
  await saved(page, "har-pdf-v2-read");
});

test("an invoice naming two orders stops, and the case says which line", async ({ page }) => {
  await investigated(page, "HOS-9721");
  await expect(page.locator(".investigation > .facts")).toContainText("manual review");
  await expect(page.locator(".finding").first()).toContainText(
    "'PO-9721 / PO-9722' at pdf:page=1;line=4 is not of the expected form",
  );
  await expect(page.locator(".state", { hasText: "Recommended next step" })).toContainText("assign_case");
  await saved(page, "har-pdf-v2-stopped");
});

test("a line printed without its price stops the invoice instead of being skipped", async ({ page }) => {
  await investigated(page, "HOS-9725");
  await expect(page.locator(".investigation > .facts")).toContainText("manual review");
  await expect(page.locator(".finding").first()).toContainText(
    "the line at pdf:page=1;line=9 in the line table could not be read",
  );
});

test("no answer on the rejected chairs: the case says nothing is recorded and whom it cannot ask", async ({ page }) => {
  await investigated(page, "HOS-9714");
  const finding = page.locator(".finding", { hasText: "were rejected at receiving" });
  await expect(finding).toContainText("no return, credit or replacement is recorded");
  // The demo tenant's policy names no owner for rejected goods (docs/receiving-disposition.md).
  await expect(page.locator(".finding", { hasText: "names no owner" })).toBeVisible();
  await saved(page, "har-pdf-v2-disposition-unknown");
  await page.getByRole("tab", { name: "Receiving" }).click();
  await expect(page.getByRole("row", { name: /^Delivered\b/ })).toContainText("20");
  await expect(page.getByRole("row", { name: /^Accepted at receiving/ })).toContainText("18");
  await expect(page.getByRole("row", { name: /^Rejected at receiving/ })).toContainText("2");
});

test("the supported layout reads and decides as before", async ({ page }) => {
  await investigated(page, "INV-9728");
  await expect(page.locator(".investigation > .facts")).toContainText("discrepancies found");
  const next = page.locator(".state", { hasText: "Recommended next step" });
  await expect(next).toContainText("create_follow_up_task");
  await expect(next).toContainText("receiving");
  await expect(page.locator(".finding", { hasText: "only 12 were delivered and accepted" })).toBeVisible();
});
