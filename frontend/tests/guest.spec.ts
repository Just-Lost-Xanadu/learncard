import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

for (const width of [1366, 390]) {
  test("游客免登录学习、刷新、注册保留进度 · " + width, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.setViewportSize({width, height: 850});
    await page.goto("/");
    const begin = page.getByRole("link", {name:"开始阅读"});
    await expect(begin).toBeVisible();
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await expect(page.getByRole("heading", {name:"资料库"})).toBeVisible();
    expect(await page.locator("body").evaluate(el => el.scrollWidth <= window.innerWidth + 1)).toBe(true);
    await page.getByRole("button", {name:"添加资料"}).click();
    await expect(page.locator(".modes button")).toHaveCount(2);
    await page.getByText("AI 制卡 · DeepSeek").click();
    await expect(page.locator(".modes button:disabled")).toHaveCount(5);
    await expect(page.getByRole("link", {name: "注册后配置"})).toBeVisible();
    await expect(page.getByRole("button", {name:"开始生成"})).toBeDisabled();
    await page.getByText("本地处理", {exact:true}).click();
    await page.locator(".ant-modal-close").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await begin.click();
    await expect(page.locator(".note")).toHaveCount(3);
    await page.locator("nav").getByText("今日复习").click();
    await page.getByRole("button",{name:/显示答案/}).click();
    await page.locator(".ratings button").nth(3).click();
    await expect(page.getByText("当前待复习 2 张")).toBeVisible();
    await page.reload();
    await expect(page.getByText("当前待复习 2 张")).toBeVisible();
    await page.locator("nav").getByText("学习统计").click();
    await expect(page.getByText(/已复习 1 \/ /)).toBeVisible();
    await page.locator(".account").getByText("注册保存").click();
    await page.getByPlaceholder("you@example.com").fill(randomUUID()+"@example.com");
    await page.getByPlaceholder("至少 6 位").fill(randomUUID());
    await page.locator("button[type=submit]").click();
    await expect(page.getByRole("button",{name:"退出登录"})).toBeVisible();
    await expect(page.locator(".doc-row")).toHaveCount(1);
    await page.locator("nav").getByText("今日复习").click();
    await expect(page.getByText("当前待复习 2 张")).toBeVisible();
    await page.getByRole("button",{name:"退出登录"}).click();
    await expect(begin).toBeVisible();
    await page.locator("nav").getByText("今日复习").click();
    await expect(page.getByText("当前待复习 3 张")).toBeVisible();
    expect(errors).toEqual([]);
  });
}
