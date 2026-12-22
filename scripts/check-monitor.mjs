// Read-only regression against the live Mac display. No phone cookie, no task actions.
import fs from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import assert from "node:assert/strict";
const { chromium } = createRequire(resolve("frontend/package.json"))("playwright");
const evidence = resolve("data/reports/ui");
fs.mkdirSync(evidence, {recursive: true});
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    locale: "zh-CN",
    reducedMotion: "reduce",
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  await page.goto("http://127.0.0.1:8444/");
  const button = (name) => page.getByRole("button", { name, exact: true });
  const phone = page.locator("h1");
  await button("连接手机").waitFor();
  await page.getByText(/^(可用|不可用)$/).waitFor({ timeout: 12000 });
  for (const width of [1440, 864, 768, 390, 375, 320]) {
    await page.setViewportSize({ width, height: 900 });
    const fit = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    assert.ok(await fit(), "看板超宽 " + width);
    if ([390, 1440].includes(width)) {
      const receipt = await page.evaluate(async () => {
        const state = await (await fetch("/status", {cache:"no-store"})).json();
        return state.latest?.phase === "played" ? state.displayed : null;
      });
      if (receipt) {
        const text = await page.getByText(/手机已显示「已开始播放」/).innerText();
        if (receipt.elapsed_ms != null) {
          assert.ok(text.includes((receipt.elapsed_ms / 1000).toFixed(2) + " 秒"));
        }
        console.log(width + "px 播放回执与执行中用时已核对");
      }
      const status = await phone.innerText();
      console.log(width + "px", status);
      const height = await page.evaluate(() => document.documentElement.scrollHeight);
      await page.setViewportSize({ width, height });
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path: evidence + "/连接看板-" + width + "px.png" });
    }
    if ([1440, 320].includes(width)) {
      const code =
        width === 1440
          ? page.waitForResponse((r) => r.url().endsWith("/pair.svg"), { timeout: 5000 })
          : null;
      await button("连接手机").click();
      if (code) assert.equal((await code).status(), 200);
      await page.getByRole("img", { name: "手机连接地址二维码" }).waitFor();
      await page.getByRole("dialog").getByText("首次配对与证书核对").click();
      assert.ok(await page.locator("dialog").evaluate((el) => el.scrollWidth <= el.clientWidth));
      assert.ok(await fit());
      await button("关闭").click();
      await page.getByRole("dialog").waitFor({ state: "hidden" });
      await button("刷新连接状态").click();
    }
  }
  assert.deepEqual(errors, []);
  console.log("Mac 看板 6 种宽度、刷新、配对二维码及证书说明通过。仅访问回环看板。");
} finally {
  await browser.close();
}
