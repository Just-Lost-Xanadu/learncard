import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

for (const width of [1366, 390]) {
  test("DeepSeek 验证、更换和删除 · " + width, async ({page, request}, info) => {
    await page.setViewportSize({width, height: 850});
    const user = await request.post("/api/auth/register", {
      data: {email: randomUUID() + "@example.com", password: randomUUID()},
    });
    const {access_token} = await user.json();
    await page.addInitScript(token => localStorage.setItem("learncard_token", token), access_token);
    const testKey = "sk-" + randomUUID();
    const account = {id:1, email:"test@example.com", is_guest:false, guest_expires_at:null};
    let saved = false;
    await page.route("**/api/me/deepseek", route => {
      const req = route.request();
      if (req.method() === "PUT" && req.postDataJSON().api_key !== testKey) {
        return route.fulfill({status:400, json:{detail:"密钥无效，请重新复制"}});
      }
      saved = req.method() === "PUT";
      return route.fulfill({json:{...account, model_enabled:saved, personal_key:saved}});
    });
    const button = (name:string) => page.getByRole("button", {name, exact:true});
    await page.goto("/");
    await page.getByRole("button", {name:"添加资料"}).click();
    await page.getByText("粘贴文本", {exact:true}).click();
    const content = page.getByPlaceholder("粘贴笔记、文章或课堂记录…");
    await content.fill("切换处理方式，保留输入文字。");
    await page.getByText("AI 制卡 · DeepSeek").click();
    const field = page.getByLabel("DeepSeek API Key", {exact:true});
    await expect(field).toBeVisible();
    await page.screenshot({path:info.outputPath("settings.png"), animations:"disabled"});
    await expect(button("开始生成")).toBeDisabled();
    await field.fill("sk-incorrect");
    await button("验证并保存").click();
    await expect(page.getByRole("alert")).toContainText("密钥无效");
    await field.fill(testKey);
    await button("验证并保存").click();
    await expect(button("开始生成")).toBeEnabled();
    expect(saved).toBe(true);
    expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(testKey);
    await page.getByRole("button", {name:/备考复习/}).click();
    await expect(page.locator(".modes button[aria-pressed=true]")).toContainText("备考复习");
    await expect(content).toHaveValue("切换处理方式，保留输入文字。");
    await button("更换").click();
    await expect(field).toHaveValue("");
    await button("取消更换").click();
    await button("删除").click();
    await page.locator(".ant-popconfirm .ant-btn-primary").click();
    await expect(field).toBeVisible();
    expect(saved).toBe(false);
    await expect(button("开始生成")).toBeDisabled();
    await page.getByText("本地处理", {exact:true}).click();
    await expect(button("开始导入")).toBeEnabled();
    await expect(content).toHaveValue("切换处理方式，保留输入文字。");
  });
}
