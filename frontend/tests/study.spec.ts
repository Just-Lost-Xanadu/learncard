import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

for (const width of [1366, 390]) {
  test(`长文学习流程 · ${width}`, async ({page}, testInfo) => {
    const errors: string[] = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.setViewportSize({width,height:850});
    async function check(name:string) {
      expect(await page.locator("body").evaluate(el => el.scrollWidth <= window.innerWidth + 1), name).toBeTruthy();
      await page.locator(".ant-modal-wrap").first().waitFor({state:"hidden"});
      await page.screenshot({animations:"disabled",path:testInfo.outputPath(name + ".png"), fullPage:true});
    }
    const button = (name:string) => page.getByRole("button",{name});
    await page.goto("/login");
    await check("login");
    await button("立即注册").click();
    await page.getByPlaceholder("you@example.com").fill(randomUUID() + "@example.com");
    await page.getByPlaceholder("至少 6 位").fill(randomUUID());
    await page.locator("button[type=submit]").click();
    await page.getByText("试读内置长文").waitFor();
    await check("empty");
    await button("新建分类").click();
    await page.getByPlaceholder("分类名称").fill("学习笔记");
    await page.locator(".ant-modal .ant-btn-primary").click();
    await button("添加资料").click();
    await page.getByText("粘贴文本",{exact:true}).click();
    await page.getByPlaceholder("资料标题（可选）").fill("队列笔记");
    await page.getByPlaceholder("粘贴笔记、文章或课堂记录…").fill(
      "# 记录\n\n最初的结果不够准确。进度的分母取决于本次快照包含的记录总数。\n\n| 班次 | 人数 | 备注 |\n| 早 | １２ | 正常 |");
    await button("开始导入").click();
    await page.getByRole("link",{name:"队列笔记.md"}).click();
    await page.locator(".note .content").first().waitFor();
    await check("workbench");
    await page.getByText(/全选待确认卡片/).click();
    await button("加入复习").click();
    await button("暂停复习").waitFor();
    await button("收藏卡片").click();
    await button("取消收藏").waitFor();
    await page.getByPlaceholder("搜索原文").fill("班次");
    await page.getByPlaceholder("搜索原文").press("Enter");
    await expect(page.locator(".passage.active")).toContainText("班次");
    if (width > 800) {
      await page.locator(".passage.active mark").first().dblclick();
      await button("选文制卡").click();
      await expect(page.locator(".ant-modal textarea").last()).toHaveValue(/班|次/);
    } else {
      await button("段落制卡").click();
    }
    await page.locator(".ant-modal textarea").first().fill("早班人数？");
    await page.locator(".ant-modal .ant-btn-primary").click();
    await expect(page.locator(".note")).toHaveCount(2);
    await page.locator("nav").getByText("资料库").click();
    await page.getByText("继续学习").waitFor();
    await check("library");
    await page.getByPlaceholder("搜索资料名称").fill("没有此资料");
    await page.getByText("没有符合条件的资料").waitFor();
    await button("清除筛选").click();
    await page.locator("nav").getByText("今日复习").click();
    await button("专注模式").click();
    await page.keyboard.press("Space");
    await page.locator(".ratings button").nth(3).waitFor();
    await check("review");
    await page.keyboard.press("4");
    await page.getByText("早班人数？").waitFor();
    await page.keyboard.press("Space");
    await page.locator(".ratings button").last().click();
    await page.getByText("今日复习完成").waitFor();
    await page.getByText("查看学习统计 →").click();
    await page.getByText("学习热力图").waitFor();
    await page.locator(".goal button").click();
    await page.getByRole("spinbutton").fill("2");
    await page.locator(".ant-modal .ant-btn-primary").click();
    await page.getByText("今天的目标已达成").waitFor();
    await expect(page.locator(".calendar span")).toHaveCount(182);
    await check("stats");
    await page.locator("nav").getByText("资料库").click();
    await button("内置资料").click();
    await page.locator(".pack").filter({hasText:"工作负载"}).getByRole("button").click();
    await page.getByRole("link",{name:/Kubernetes · 工作负载/}).click();
    await expect(page.locator(".note")).not.toHaveCount(0);
    await page.getByPlaceholder("搜索原文").fill("节点");
    await page.getByPlaceholder("搜索原文").press("Enter");
    await expect(page.locator(".passage.active mark").first()).toHaveText("节点");
    await check("article");
    await page.locator("nav").getByText("资料库").click();
    await button("添加资料").click();
    await page.locator("input[type=file]").setInputFiles({
      name:"实验笔记.txt", mimeType:"text/plain",
      buffer:Buffer.from("第一节\n\n复习间隔取决于上一次的评分和连续成功次数。"),
    });
    await button("开始导入").click();
    await page.getByRole("link",{name:"实验笔记.txt"}).click();
    await expect(page.locator(".note .content")).toContainText("上一次的评分");

    expect(errors).toEqual([]);
  });
}
