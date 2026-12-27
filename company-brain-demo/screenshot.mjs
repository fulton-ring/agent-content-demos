// Screenshots each first-minute page in results/ at a laptop size.
import { readdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const dir = path.join(import.meta.dirname, "results");
const pages = readdirSync(dir).filter(
	(f) => f.startsWith("page-") && f.endsWith(".html"),
);
if (pages.length === 0)
	throw new Error("no results/page-*.html: run eval.py first");
const browser = await chromium.launch();
const page = await browser.newPage({
	viewport: { width: 1280, height: 900 },
	deviceScaleFactor: 2,
});
for (const file of pages) {
	await page.goto(`file://${path.join(dir, file)}`, {
		waitUntil: "networkidle",
	});
	const out = path.join(dir, file.replace(".html", ".png"));
	await page.screenshot({ path: out, fullPage: true });
	console.log(`screenshot -> results/${path.basename(out)}`);
}
await browser.close();
