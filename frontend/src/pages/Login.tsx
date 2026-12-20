import { Brand, Landscape } from "../components/Brand";
import { MailOutlined, LockOutlined, UserOutlined, ArrowRightOutlined } from "@ant-design/icons";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, Form, Input, message } from "antd";
import { client, errMsg, setToken } from "../api/client";

export default function Login({guest}: {guest: boolean}) {
  const [params] = useSearchParams();
  const [tab, setTab] = useState(params.has("register") ? "register" : "login");
  const [loading, setLoading] = useState(false);

  async function submit(values: { email: string; password: string; nickname?: string }) {
    setLoading(true);
    try {
      const url = tab === "login" ? "/auth/login" : guest ? "/auth/claim" : "/auth/register";
      const { data } = await client.post(url, values);
      setToken(data.access_token);
      location.replace(params.has("ai") ? "/documents?ai=1" : "/documents");
    } catch (error) {
      message.error(errMsg(error));
    } finally {
      setLoading(false);
    }
  }

  const login = tab === "login";
  return <main className="welcome">
    <section className="story">
      <Brand />
      <div>
        <h1>读过的知识，<br />让它留在记忆里。</h1>
        <p>把长文和笔记变成复习卡片。<br />随时回到原文，按记忆间隔安排下一次复习。</p>
      </div>
      <Landscape />
    </section>
    <section className="auth">
      <div className="auth-inner">
        <h2>{login ? "欢迎回来" : "创建账号"}</h2>
        <p>{guest
          ? login ? "登录已有账号会切换资料库，当前体验记录不会合并。" : "注册后保留当前资料、卡片和复习记录，可跨设备继续学习。"
          : login ? "登录 LearnCard，继续上次的学习。" : "整理第一份资料，开始每天的复习。"}</p>
        <Form key={tab} layout="vertical" size="large" requiredMark={false} onFinish={submit}>
          <Form.Item name="email" label="邮箱" rules={[{ required: true, type: "email", message: "请输入有效邮箱" }]}>
            <Input autoComplete="email" prefix={<MailOutlined />} placeholder="you@example.com" />
          </Form.Item>
          {!login && <Form.Item name="nickname" label="昵称（可选）">
            <Input autoComplete="nickname" prefix={<UserOutlined />} maxLength={64} placeholder="如何称呼你" />
          </Form.Item>}
          <Form.Item name="password" label="密码" rules={[{ required: true, min: 6, max: 64, message: "请输入 6 至 64 位密码" }]}>
            <Input.Password prefix={<LockOutlined />} autoComplete={login ? "current-password" : "new-password"} placeholder={login ? "请输入密码" : "至少 6 位"} />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading}>
            {login ? "登录" : "注册并登录"}<ArrowRightOutlined />
          </Button>
        </Form>
        <div className="switch">{login ? "还没有账号？" : "已有账号？"}
          <Button type="link" disabled={loading} onClick={() => setTab(login ? "register" : "login")}>
            {login ? "立即注册" : "返回登录"}
          </Button>
        </div>
        <Link className="back-study" to="/documents">{guest ? "返回资料库" : "免注册体验"}</Link>
      </div>
    </section>
  </main>;
}
