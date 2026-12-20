import { useState } from "react";
import { Checkbox, InputNumber, Input, Modal, Segmented, Select, Upload, message, type UploadFile } from "antd";
import { InboxOutlined } from "@ant-design/icons";
import DeepSeekSettings from "./DeepSeekSettings";
import ModeSelect from "./ModeSelect";
import { type Account, errMsg } from "../api/client";

interface Props {
  startAI: boolean;
  account: Account;
  onAccount: (account: Account) => void;
  decks: {id: number; name: string}[];
  selected?: number;
  loading: boolean;
  close: () => void;
  upload: (file: File, mode: string, deck?: number, focus?: string, preview?: boolean, limit?: number) => Promise<void>;
}

export default function ImportDialog({startAI, account, onAccount, decks, selected, loading, close, upload}: Props) {
  const [files, setFiles] = useState<UploadFile[]>([]);
  const [paste, setPaste] = useState(false);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [ai, setAi] = useState(startAI);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(false);
  const [aiMode, setAiMode] = useState("understand");
  const [localMode, setLocalMode] = useState("extract");
  const mode = ai ? aiMode : localMode;
  const blocked = ai && (!account.model_enabled || editing || saving);
  const [focus, setFocus] = useState("");
  const [deck, setDeck] = useState(selected || 0);
  const [preview, setPreview] = useState(true);
  const [limit, setLimit] = useState<number | null>(30);
  const generated = mode !== "template" && mode !== "import";
  const local = !ai;

  async function submit() {
    if (blocked || loading) return;
    const file = paste
      ? new File([text], (title.trim() || text.trim().split("\n")[0].slice(0, 28) || "学习笔记") + ".md")
      : files[0]?.originFileObj;
    if (!file || (paste && !text.trim())) return message.warning(paste ? "请粘贴正文" : "请选择文件");
    if (account.is_guest && file.size > 5 * 1024 * 1024) return message.warning("游客上传文件请控制在 5 MB 以内");
    try {
      await upload(file, mode, deck, local ? undefined : focus.trim(), preview && mode !== "template", generated && limit ? limit : undefined);
      close();
    } catch (error) { message.error(errMsg(error)); }
  }

  return <Modal title="添加资料" width={650} open onCancel={() => !loading && !saving && close()} onOk={submit}
    okButtonProps={{disabled: blocked}} cancelButtonProps={{disabled: saving || loading}}
    okText={local ? "开始导入" : "开始生成"} confirmLoading={loading}>
    <div className="row dialog-row">
      <Segmented options={["上传文件", "粘贴文本"]} onChange={v => setPaste(v === "粘贴文本")} />
      <Select aria-label="选择分类" value={deck} onChange={setDeck} style={{ width: 150 }}
        options={[{label: "未分类", value: 0}, ...decks.map(d => ({label: d.name, value: d.id}))]} />
    </div>
    {paste ? <>
      <Input value={title} maxLength={100} onChange={e => setTitle(e.target.value)} placeholder="资料标题（可选）" />
      <Input.TextArea rows={6} value={text} showCount style={{margin: "10px 0 18px"}}
        onChange={e => setText(e.target.value)} placeholder="粘贴笔记、文章或课堂记录…" />
    </> : <Upload.Dragger fileList={files} maxCount={1} accept={mode === "import" ? ".md,.txt" : ".docx,.pdf,.md,.txt"}
      beforeUpload={() => false} onChange={({fileList}) => setFiles(fileList)}>
      <InboxOutlined style={{fontSize: 34, color: "var(--green)"}} />
      <div>点击选择文件，或拖拽到这里</div>
      <small>{mode === "import" ? "TXT、Markdown" : "DOCX、文本型 PDF、MD、TXT"} · 最大 {account.is_guest ? 5 : 20} MB</small>
    </Upload.Dragger>}
    <div className="method-tabs">
      <Segmented block disabled={saving || loading} value={ai ? "ai" : "local"}
        options={[{label: "本地处理", value: "local"}, {label: "AI 制卡 · DeepSeek", value: "ai"}]}
        onChange={v => {setAi(v === "ai"); setEditing(false);}} />
    </div>
    {ai && <DeepSeekSettings account={account} onAccount={onAccount} busy={saving || loading} setBusy={setSaving}
      hasDraft={!!(text || title || files.length)} editing={editing} setEditing={setEditing} />}
    <ModeSelect value={mode} onChange={ai ? setAiMode : setLocalMode} local={local} disabled={blocked || loading} />
    {account.is_guest && local && <small className="guest-quota">体验模式最多保留 6 份资料（含示例）。</small>}
    {!blocked && mode !== "template" && <div className="row plan-options">
      <Checkbox checked={preview} onChange={e => setPreview(e.target.checked)}>预览后再加入复习</Checkbox>
      {generated && <label>最多生成 <InputNumber min={1} max={300} precision={0} value={limit}
        placeholder="自动" onChange={setLimit} aria-label="卡片上限" /> 张</label>}
    </div>}
    {!blocked && <div className="notice">
      {mode === "extract" ? "本地处理，最多 20 万字符。保留正文，按段落提取填空题，可在工作台选文补卡。无需预先整理问答。"
        : mode === "import" ? <>本地处理，UTF-8 文本，最多 3 万字符。每组之间空一行。<br/>问：什么是间隔复习？<br/>答：分散在不同时间复习同一内容。</>
        : <>{account.personal_key ? "正文和补充要求将发送至 DeepSeek，费用由你的账号承担。" : "正文和补充要求将发送至站点配置的模型服务。"}最多 3 万字符。
          <Input.TextArea rows={2} value={focus} onChange={e => setFocus(e.target.value)} placeholder="补充要求（可选）" /></>}
    </div>}
  </Modal>;
}
