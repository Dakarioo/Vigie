/** Checks shared by both distributions: automated accessibility rules, and width of the page. */
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

const SIZES = [
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
  { width: 1280, height: 720 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
];

/** Defects of each address, on each screen. */
export async function inspect(page: Page, addresses: string[]): Promise<string[]> {
  const defects: string[] = [];
  for (const address of addresses) {
    for (const size of SIZES) {
      await page.setViewportSize(size);
      await page.goto(address);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.locator(".loading")).toHaveCount(0);
      const place = `${address} ${size.width}px`;
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      if (overflow > 0) defects.push(`${place}: overflows by ${overflow}px`);
      if (size.width !== 1440 && size.width !== 390) continue;
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();
      for (const { id, nodes } of violations) {
        for (const node of nodes) defects.push(`${place}: ${id} ${node.target.join(" ")}`);
      }
    }
  }
  return defects;
}
