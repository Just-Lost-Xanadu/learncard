import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("资料恰好满一页时隐藏下一页，新增一份后可以翻页", async ({page, request}) => {
  const login = await request.post("/api/auth/register", {
    data: { email: randomUUID() + "@example.com", password: randomUUID() },
  });
  expect(login.ok()).toBeTruthy();
  const { access_token } = await login.json();
  async function upload(index: number) {
    const result = await request.post("/api/documents", {
      headers: { Authorization: "Bearer " + access_token },
      multipart: { mode: "extract", file: {
        name: "讲义-" + index + ".txt", mimeType: "text/plain",
        buffer: Buffer.from("讲义第 " + index + " 节，间隔复习可以帮助巩固记忆。"),
      } },
    });
    expect(result.ok()).toBeTruthy();
  }
  for (let i = 1; i <= 20; i++) await upload(i);
  await page.addInitScript(token => localStorage.setItem("learncard_token", token), access_token);
  await page.goto("/documents");
  const rows = page.locator(".doc-row");
  const next = page.getByRole("button", { name: "下一页" });
  await expect(rows).toHaveCount(20);
  await expect(next).toHaveCount(0);
  await upload(21);
  await page.reload();
  await next.click();
  await expect(rows).toHaveCount(1);
  await expect(rows).toContainText("讲义-1.txt");
  await expect(next).toBeDisabled();
});
