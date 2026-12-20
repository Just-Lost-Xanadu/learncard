import { useState } from "react";
import { Button, Input, Popconfirm, message } from "antd";
import { CheckCircleFilled, ExportOutlined, KeyOutlined } from "@ant-design/icons";
import { Link } from "react-router-dom";
import { client, errMsg, type Account } from "../api/client";

interface Props {
  account: Account;
  onAccount: (account: Account) => void;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  editing: boolean;
  setEditing: (editing: boolean) => void;
  hasDraft: boolean;
}

export default function DeepSeekSettings({account, onAccount, busy, setBusy, editing, setEditing, hasDraft}: Props) {
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const configured = account.model_enabled;
  const personal = account.personal_key;

  async function update(remove = false) {
    if (busy || (!remove && !key.trim())) return;
    if (!remove && !window.isSecureContext) {
      setError("请使用 HTTPS 或本机地址设置密钥");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const url = "/me/deepseek";
      const {data} = remove ? await client.delete<Account>(url)
        : await client.put<Account>(url, {api_key: key.trim()}, {timeout: 15000});
      onAccount(data);
      setKey("");
      setEditing(false);
      message.success(remove ? "已删除个人密钥" : "已验证并保存 DeepSeek 密钥");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  return <section className="deepseek" aria-label="DeepSeek 设置">
    {account.is_guest ? <>
      <div className="row">
        <strong>用 DeepSeek 生成学习卡片</strong>
        <Link to="/login?register=1&ai=1">注册后配置</Link>
      </div>
      <small>已有账号可 <Link to="/login?ai=1">登录</Link> 后添加个人密钥。游客可使用本地处理。</small>
      {hasDraft && <small>离开此页会清空尚未提交的资料。</small>}
    </> : configured && !editing ? <>
      <div className="row">
        <strong><CheckCircleFilled /> {personal ? "DeepSeek · 个人密钥" : "已使用站点配置"}</strong>
        <div className="tools">
          <Button size="small" type="link" disabled={busy} onClick={() => {setEditing(true); setError("");}}>
            {personal ? "更换" : "使用个人密钥"}
          </Button>
          {personal && <Popconfirm title="删除个人密钥？" description="未完成的 AI 任务可能中断，已生成的卡片不受影响。"
            okText="删除" cancelText="取消" onConfirm={() => update(true)}>
            <Button size="small" type="text" danger disabled={busy}>删除</Button>
          </Popconfirm>}
        </div>
      </div>
    </> : <>
      <div className="row">
        <strong>DeepSeek API Key</strong>
        <a href="https://platform.deepseek.com/api_keys" target="_blank" rel="noreferrer">获取密钥 <ExportOutlined /></a>
      </div>
      <div className="key-entry">
        <Input.Password prefix={<KeyOutlined />} aria-label="DeepSeek API Key" placeholder="粘贴 sk- 开头的密钥"
          autoComplete="off" maxLength={220} disabled={busy} value={key} onPressEnter={() => update()}
          onChange={e => {setKey(e.target.value); setError("");}} />
        <Button type="primary" loading={busy} disabled={!key.trim()} onClick={() => update()}>验证并保存</Button>
      </div>
      <div className="row">
        <small>密钥按账号加密保存。验证只查询可用模型。</small>
        {configured && <Button type="link" size="small" disabled={busy} onClick={() => {
          setKey(""); setError(""); setEditing(false);
        }}>取消更换</Button>}
      </div>
    </>}
    {error && <div role="alert" className="key-error">{error}</div>}
  </section>;
}
