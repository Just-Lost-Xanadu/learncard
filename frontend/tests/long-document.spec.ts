import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("虚拟列表跨屏搜索、双向定位和恢复阅读位置", async ({page, request}) => {
  const login = await request.post("/api/auth/register", {
    data: { email: randomUUID() + "@example.com", password: randomUUID() },
  });
  expect(login.ok()).toBeTruthy();
  const { access_token } = await login.json();
  const headers = { Authorization: "Bearer " + access_token };
  const text = Array.from({length: 240}, (_, i) =>
    "# 章节 " + i + "\n\n窗口编号" + i + "的处理时间取决于记录到达的速度。\n"
  ).join("\n");
  const upload = await request.post("/api/documents", {
    headers, multipart: {mode: "extract", file: {
      name: "long.md", mimeType: "text/markdown", buffer: Buffer.from(text),
    }},
  });
  expect(upload.ok()).toBeTruthy();
  const { document_id } = await upload.json();
  const path = "/documents/" + document_id;
  const chunks = await (await request.get("/api" + path + "/chunks", { headers })).json();
  expect(chunks.length).toBe(240);
  await page.addInitScript(token => localStorage.setItem("learncard_token", token), access_token);
  await page.goto(path);
  await expect(page.locator(".note.active")).toBeInViewport();
  expect(await page.locator(".passage").count()).toBeLessThan(40);
  expect(await page.locator(".note").count()).toBeLessThan(40);
  const search = page.getByPlaceholder("搜索原文");
  await search.fill("窗口编号");
  await search.press("Enter");
  await expect(page.locator(".passage.active")).toContainText("窗口编号0的");
  await search.press("Enter");
  await expect(page.locator(".passage.active")).toContainText("窗口编号1的");
  await search.fill("窗口编号239");
  await search.press("Enter");
  await expect(page.locator(".passage.active mark")).toBeInViewport();
  await expect(page.locator(".note.active")).toBeInViewport();
  await expect(page.locator(".note.active .anchor")).toContainText("240");
  await search.clear();
  await page.getByTitle("切换字号").click();
  await page.locator(".stack").evaluate(el => el.scrollTop = 0);
  await page.locator(".note").first().locator(".content").click();
  await expect(page.locator(".passage.active")).toContainText("窗口编号0");
  await expect(page.locator(".passage.active")).toBeInViewport();
  await page.goto(path + "?chunk=" + chunks[170].id);
  await expect(page.locator(".passage.active")).toContainText("窗口编号170");
  await expect(page.locator(".passage.active")).toBeInViewport();
  await expect(page.locator(".note.active")).toBeInViewport();
});
