// Launch a pinned, temporary Chrome profile against the separate local test server.
import { createRequire } from "node:module";
import { resolve } from "node:path";
import fs from "node:fs";
import { X509Certificate, createHash } from "node:crypto";
import assert from "node:assert/strict";
const { chromium } = createRequire(resolve("frontend/package.json"))("playwright");
const dir = process.env.UI_DIR;
if (!dir || !dir.includes("/data/tmp/")) throw Error("Use scripts/check-ui.py");
const invite = fs.readFileSync(dir + "/.env", "utf8").match(/^INVITE_CODE=(.+)$/m)[1];
const cert = new X509Certificate(fs.readFileSync(dir + "/cert/server.pem"));
const pin = createHash("sha256")
  .update(cert.publicKey.export({ type: "spki", format: "der" }))
  .digest("base64");
const base = "https://127.0.0.1:" + process.env.UI_PORT;
const evidence = resolve("data/reports/ui");
fs.mkdirSync(evidence, {recursive: true});
const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--ignore-certificate-errors-spki-list=" + pin],
});
let step = "启动";
try {
  const p = await browser.newPage({
    viewport: { width: 390, height: 844 },
    locale: "zh-CN",
    reducedMotion: "reduce",
  });
  p.setDefaultTimeout(12000);
  const button = (name) => p.getByRole("button", { name, exact: true });
  const board = await browser.newPage({ viewport: { width: 1100, height: 900 }, locale: "zh-CN" });
  board.setDefaultTimeout(12000);
  const title = (name, timeout = 12000) =>
    board.getByRole("heading", { name, exact: true }).waitFor({ timeout });
  const update = () => board.getByRole("button", { name: "刷新连接状态" }).click();
  const url = "http://127.0.0.1:" + process.env.MONITOR_PORT;
  await board.goto(url);
  await title("等待手机连接");
  await board.getByRole("button", { name: "连接手机" }).click();
  await board.getByRole("dialog").getByText(base, { exact: true }).waitFor();
  await board.getByRole("button", { name: "关闭" }).click();
  assert.ok(!(await board.locator("body").innerText()).includes(invite), "看板泄露了邀请码");
  const screen = async (name, options = {}) => {
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    const original = p.viewportSize();
    const height = await p.evaluate(() => document.documentElement.scrollHeight);
    if (height > original.height) await p.setViewportSize({ ...original, height });
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.screenshot({ path: evidence + "/" + name + ".png", ...options });
    if (height > original.height) await p.setViewportSize(original);
  };
  const width = (width, height) => p.setViewportSize({ width, height });
  const wait = async (text) => p.getByText(text, { exact: true }).first().waitFor();
  const fill = async (text) => {
    await p.locator("#cmd").fill(text);
    await button("核对指令").click();
  };
  const login = async () => {
    await p.locator("#pass").fill(invite);
    await button("连接设备").click();
    await p.locator("#cmd").waitFor();
  };
  step = "登录界面";
  await p.goto(base);
  await p.locator("#pass").waitFor();
  await screen("登录-390px");
  await width(1440, 900);
  await screen("登录-1440px");
  await button("在哪里查看邀请码？").click();
  await wait("邀请码");
  step = "登录鉴权";
  await login();
  await p.getByText("Mac 已连接", { exact: false }).waitFor();
  await title("手机已连接");
  step = "手机离开网页与恢复";
  await p.goto("about:blank");
  await title("手机暂时没有响应", 23000);
  await p.goto(base);
  await p.locator("#cmd").waitFor();
  await title("手机已连接");
  step = "看板断线和恢复";
  await board.context().setOffline(true);
  await title("Mac 服务连接中断");
  await board.context().setOffline(false);
  await title("手机已连接");
  console.log("隔离环境中，手机登录、离开网页后超时、恢复前台、看板断线重连通过。");
  await screen("控制首页-1440px");
  await width(390, 844);
  await screen("控制首页-390px");
  step = "A4";
  await fill("帮我订机票");
  await wait("无法识别，请重试");
  await screen("拒绝无关指令-390px");
  await button("重新输入").click();
  step = "A5";
  await fill("请帮我加入腾讯会议 123456789");
  await wait("请核对入会信息");
  await update();
  await title("等待确认");
  assert.ok(!(await board.locator("body").innerText()).includes("123456789"));
  await p.reload();
  await wait("请核对入会信息");
  await screen("核对指令-390px", { mask: [p.locator(".number strong")], maskColor: "#764d46" });
  await button("取消").click();
  await p.locator("#cmd").waitFor();
  await board.getByText("已取消", { exact: true }).waitFor();
  step = "A6";
  await fill("请帮我加入腾讯会议 123456789");
  await button("修改").click();
  await fill("进入会议 012-345-6789");
  await wait("012 345 6789");
  step = "受控模拟与重试";
  await button("确认入会").click();
  await wait("执行中");
  await wait("入会失败");
  await board.getByText("入会失败", { exact: true }).waitFor();
  await board.getByText(/手机已显示「入会失败」/).waitFor();
  const timing = await p.getByText("执行中状态已显示", { exact: false }).innerText();
  assert.ok(Number(timing.match(/[0-9.]+/)[0]) <= 5);
  await button("重试并核对").click();
  assert.ok((await p.locator("#cmd").inputValue()).includes("012"));
  await button("核对指令").click();
  step = "日志中断时从待核对恢复并显示成功";
  await p.route("**/api/v1/logs", (route) => route.abort());
  await button("确认入会").click();
  await wait("执行中");
  await wait("结果待核对");
  await wait("已加入");
  await board.getByText("已加入", { exact: true }).waitFor();
  await board.getByText(/手机已显示「已加入」/).waitFor();
  await p.unroute("**/api/v1/logs");
  await p.reload();
  await p.getByRole("status", { name: "", exact: true }).filter({ hasText: "已加入" }).first().waitFor();
  console.log("模拟回执通过，日志不可用时结果仍显示，重新载入恢复同一任务，Mac 收到手机页面回执。");
  await button("返回首页").click();
  await p.locator("#cmd").waitFor();
  step = "模拟记录";
  await p.locator("summary").first().click();
  const logs = await p.locator(".logs").innerText();
  assert.ok(!/0123|1234|012 345/.test(logs), "日志未脱敏");
  assert.ok(logs.includes("已加入") && logs.includes("入会失败"), "日志状态没有及时更新");
  for (const w of [320, 375, 390, 768, 1440]) {
    await width(w, 880);
    assert.equal(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  }
  step = "模拟建会前检查，未就绪时阻止确认";
  // The separate test executor reads only this test profile's simulated switch state.
  function simulateQuick(value) {
    fs.writeFileSync(dir + "/quick-next", value);
    fs.renameSync(dir + "/quick-next", dir + "/quick-status");
  }
  simulateQuick("create_media");
  let attempts = 0;
  p.on("request", (req) => {
    if (req.method() === "POST" && req.url().endsWith("/confirm")) attempts++;
  });
  await width(390, 844);
  await button("创建会议").click();
  await button("核对指令").click();
  await wait("请核对建会信息");
  assert.ok(await button("确认建会").isDisabled());
  await p.getByRole("checkbox").check();
  const preflight = p.locator(".preflight");
  await preflight.getByText(/还未确认入会麦克风/).waitFor();
  assert.ok(await button("确认建会").isDisabled());
  await screen("音视频待核对-模拟-390px");
  simulateQuick("home");
  await preflight.getByText(/已找到主页/).waitFor();
  assert.ok(await button("确认建会").isDisabled());
  simulateQuick("ready");
  await preflight.getByText(/主页就绪/).waitFor();
  assert.ok(await button("确认建会").isEnabled());
  simulateQuick("create_media");
  await preflight.getByText(/还未确认入会麦克风/).waitFor();
  assert.ok(await button("确认建会").isDisabled());
  assert.equal(attempts, 0);
  simulateQuick("ready");
  await p.reload();
  await wait("请核对建会信息");
  assert.ok(await button("确认建会").isDisabled());
  await preflight.getByText(/主页就绪/).waitFor();
  assert.ok(await button("确认建会").isDisabled());
  await p.getByRole("checkbox").check();
  assert.ok(await button("确认建会").isEnabled());
  step = "建会独立确认、号码展示和清理";
  await screen("确认建会-390px");
  await width(1440, 900);
  await screen("确认建会-1440px");
  await width(390, 844);
  await button("确认建会").click();
  await wait("执行中");
  await wait("已创建");
  assert.equal(attempts, 1);
  const code = p.locator(".delivered strong");
  assert.equal((await code.innerText()).replace(/\s/g, ""), "098765432");
  await board.getByText(/手机已显示「已创建」/).waitFor();
  assert.ok(!(await board.locator("body").innerText()).replace(/\s/g, "").includes("098765432"));
  await screen("已创建-模拟-390px", { mask: [code], maskColor: "#764d46" });
  const elapsed = await p.getByText("执行中状态已显示", { exact: false }).innerText();
  assert.ok(Number(elapsed.match(/[0-9.]+/)[0]) <= 5);
  await p.reload();
  await p.getByRole("status").filter({ hasText: "已创建" }).first().waitFor();
  assert.equal(await code.count(), 0);
  assert.ok(!(await p.locator("body").innerText()).replace(/\s/g, "").includes("098765432"));
  await button("返回首页").click();
  await p.locator("#cmd").waitFor();
  assert.ok(!(await p.locator(".logs").textContent()).replace(/\s/g, "").includes("098765432"));
  console.log("模拟建会、回执、号码清理与脱敏通过。", elapsed);
  step = "播放确认、取消与修改";
  await width(390, 844);
  await button("播放电影").click();
  await button("核对指令").click();
  await wait("请核对播放内容");
  await screen("手机播放确认-390px");
  await width(1440, 900);
  await screen("手机播放确认-1440px");
  await width(390, 844);
  await button("修改").click();
  assert.ok((await p.locator("#cmd").inputValue()).includes("热门电影"));
  await button("核对指令").click();
  await wait("请核对播放内容");
  await button("取消").click();
  const beforeMovie = attempts;
  const reasons = ["网络或视频网站不可用", "没有找到相关视频", "找到视频但没有开始播放"];
  for (const [i, reason] of reasons.entries()) {
    step = "受控故障 B" + (7 + i) + " " + reason;
    if (i !== 1) await button("播放电影").click();
    assert.ok((await p.locator("#cmd").inputValue()).includes("热门电影"));
    await button("核对指令").click();
    await wait("请核对播放内容");
    await board.getByRole("heading", { name: "播放任务", exact: true }).waitFor();
    assert.equal(attempts, beforeMovie + i);
    await button("确认播放").click();
    await wait("执行中");
    await p.getByRole("status").filter({ hasText: "播放失败" }).first().waitFor({ timeout: 75000 });
    const message = await p.locator(".result p").first().innerText();
    assert.ok(message.includes(reason), message);
    await board.getByText(/手机已显示「播放失败」/).waitFor();
    const timing = await p.getByText("执行中状态已显示", { exact: false }).innerText();
    assert.ok(Number(timing.match(/[0-9.]+/)[0]) <= 5);
    if (i === 0) {
      await p.waitForTimeout(5200);
      assert.equal(attempts, beforeMovie + 1);
      await screen("B10-等待后未重试-390px");
    }
    for (const size of [320, 375, 390, 768, 1440]) {
      await width(size, 880);
      assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    }
    await width(390, 844);
    await screen("B" + (7 + i) + "-受控故障-390px");
    console.log(step, timing);
    assert.equal(attempts, beforeMovie + i + 1);
    await button(i === 0 ? "重试并核对" : "结束").click();
    await p.locator("#cmd").waitFor();
  }
  const movieLog = await p.locator(".logs").textContent();
  assert.ok(reasons.every((r) => movieLog.includes(r)));
  await button("退出登录").click();
  await p.locator("#pass").waitFor();
  await title("等待手机连接");
  console.log("登录、宽度、A4、A5、刷新恢复、修改、重试、脱敏和退出通过。模拟 Mac 回执，" + timing);
} catch (e) {
  console.error(
    "检查失败步骤",
    step,
    e.name,
    String(e.message)
      .split("\n")[0]
      .replaceAll(invite, "[redacted]")
      .replace(/\d{5,}/g, "…"),
  );
  process.exitCode = 1;
} finally {
  await browser.close();
}
