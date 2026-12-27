import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, Dropdown, Empty, Input, Modal, Popconfirm, Progress, Select, Spin, Tag, message } from "antd";
import { ArrowRightOutlined, BookOutlined, ClockCircleOutlined, DeleteOutlined, EditOutlined,
  FolderOutlined, MoreOutlined, PlusOutlined, SearchOutlined, ReadOutlined } from "@ant-design/icons";
import { client, errMsg, streamProgress, type Account, type DocumentItem, type ProgressEvent } from "../api/client";
import { MODES } from "../components/ModeSelect";
import { Landscape } from "../components/Brand";
import ImportDialog from "../components/ImportDialog";
import Library from "../components/Library";

interface Deck { id: number; name: string }
interface Recent {
  id: number; filename: string; chunk_count: number; card_count: number;
  idx: number; chunk_id: number; viewed_at: string;
}

const sampleText = [
  "问：什么是间隔复习？\n答：将同一内容分散在不同时间复习，逐渐拉长复习间隔。",
  "问：翻看答案前可以做什么？\n答：先尝试独立回忆，再对照答案检查遗漏。",
  "问：忘记一张卡时，下一次安排在什么时候？\n答：选择「完全忘记」后，系统将间隔重置为一天。",
].join("\n\n");

const STATUS_TAG: Record<string, { color: string; text: string }> = {
  pending: { color: "default", text: "排队中" },
  parsing: { color: "processing", text: "解析中" },
  generating: { color: "processing", text: "生成中" },
  done: { color: "success", text: "已完成" },
  cancelled: { color:"default", text:"已取消" },
  failed: { color: "error", text: "失败" },
};

export default function Documents({account, onAccount}: {account: Account; onAccount: (account: Account) => void}) {
  const [decks, setDecks] = useState<Deck[]>([]);
  const [recent, setRecent] = useState<Recent[]>([]);
  const [deck, setDeck] = useState<number>();
  const [editing, setEditing] = useState<Deck>();
  const [name, setName] = useState("");
  const [query, setQuery] = useState("");
  const [state, setState] = useState("");
  const [failed, setFailed] = useState(false);
  const [list, setList] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [params, setParams] = useSearchParams();
  const startAI = params.get("ai") === "1";
  const [open, setOpen] = useState(false);
  function closeImport() {
    setOpen(false);
    if (startAI) setParams({}, {replace:true});
  }
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState<Record<number, ProgressEvent>>({});
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision((n) => n + 1);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([client.get<Deck[]>("/decks", {signal}), client.get<Recent[]>("/recent", {signal})])
      .then(([categories, history]) => {
        if (!signal.aborted) { setDecks(categories.data); setRecent(history.data); }
      }).catch(error => { if (!signal.aborted) message.error(errMsg(error)); });
    return () => controller.abort();
  }, [revision]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    async function load() {
      try {
        const { data, headers } = await client.get<DocumentItem[]>("/documents", {
          params: { page, size: 20, state, deck_id: deck, q: query }, signal,
        });
        if (signal.aborted) return;
        if (!data.length && page > 1) {
          setPage(page - 1);
          return;
        }
        setFailed(false);
        setList(data);
        setHasNext(headers["x-has-next"] === "true");
      } catch (error) {
        if (!signal.aborted) { setFailed(true); message.error(errMsg(error)); }
      } finally {
        if (!signal.aborted) setLoading(false);
      }
    }
    const timer = window.setTimeout(load, query ? 220 : 0);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [page, revision, query, deck, state]);

  useEffect(() => {
    const active = list.filter((doc) => !["done", "failed", "cancelled"].includes(doc.status));
    if (!active.length) return;
    const controller = new AbortController();
    const { signal } = controller;
    let retry: number | undefined;
    // 限制长连接数量，给上传、列表等请求留出连接。
    for (const { id, attempt } of active.slice(0, 3)) {
      streamProgress(id, (event) => {
        if (signal.aborted) return;
        if (event.attempt !== undefined && event.attempt !== attempt) {
          refresh();
          return;
        }
        setProgress((prev) => ({ ...prev, [id]: { ...event, attempt } }));
        if (event.stage === "done" || event.stage === "failed" || event.stage === "cancelled") refresh();
      }, signal).catch(() => {
        if (!signal.aborted && !retry) retry = window.setTimeout(refresh, 3000);
      });
    }
    const timer = window.setTimeout(refresh, active.length > 3 ? 15000 : 60000);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      window.clearTimeout(retry);
    };
  }, [list]);

  async function uploadFile(file: File, mode: string, category?: number, focus?: string, preview = false, limit?: number) {
    const form = new FormData();
    form.append("file", file);
    form.append("mode", mode);
    form.append("preview", String(preview));
    if (limit) form.append("card_limit", String(limit));
    if (category) form.append("deck_id", String(category));
    if (focus) form.append("focus", focus);
    setUploading(true);
    try {
      await client.post("/documents", form);
      message.success("已提交，正在后台处理");
      setPage(1); setQuery(""); setState(""); setDeck(undefined);
    } finally { setUploading(false); refresh(); }
  }

  async function change(action: () => Promise<unknown>, after?: () => void) {
    try { await action(); after?.(); refresh(); }
    catch (error) { message.error(errMsg(error)); }
  }

  function editDeck(item: Deck = {id: 0, name: ""}) {
    setName(item.name);
    setEditing(item);
  }

  const current = decks.find(d => d.id === deck);
  const categories = [{id: 0, name: "未分类"}, ...decks];
  const filtered = !!(query || state || deck !== undefined);
  const latest = recent[0];
  const starter = account.is_guest && !filtered && !latest && !failed && list.slice().reverse().find(doc => doc.status === "done" && !doc.preview && doc.card_count > 0);
  const destination = (doc: DocumentItem) => {
    const position = recent.find(item => item.id === doc.id);
    return "/documents/" + doc.id + (position ? "?chunk=" + position.chunk_id : "");
  };
  const empty = !filtered && !loading && !failed && !list.length;
  return <>
    <div className="row page-head">
      <h1>资料库</h1>
      <div className="tools">
        <Button icon={<BookOutlined />} onClick={() => setLibraryOpen(true)}>内置资料</Button>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>添加资料</Button>
      </div>
    </div>

    {starter ? <section className="recent intro starter">
      <div className="continue">
        <div className="kicker"><ReadOutlined /> 游客体验</div>
        <h2>从一张卡片开始</h2>
        <p>选中原文制卡，或直接翻卡自测。</p>
        <div className="tools">
          <Link className="primary-action" to={destination(starter)}>开始阅读 <ArrowRightOutlined /></Link>
          <Link to="/review">试试复习 <ArrowRightOutlined /></Link>
        </div>
      </div>
      <Landscape />
    </section> : latest ? <section className="recent">
      <div className="continue">
        <div className="kicker"><ClockCircleOutlined /> 最近学习</div>
        <h2>{latest.filename}</h2>
        <small>上次读到第 {latest.idx + 1} / {latest.chunk_count} 段 · {latest.card_count} 张卡片</small>
        <Link to={`/documents/${latest.id}?chunk=${latest.chunk_id}`}>继续学习 <ArrowRightOutlined /></Link>
      </div>
      {recent.length > 1 ? <div className="history">{recent.slice(1).map(d =>
        <Link key={d.id} to={`/documents/${d.id}?chunk=${d.chunk_id}`}>
          <ReadOutlined /><span>{d.filename}</span><ArrowRightOutlined />
        </Link>)}</div> : <Landscape />}
    </section> : <section className="recent intro">
      <div className="continue">
        <div className="kicker"><ReadOutlined /> 阅读与复习</div>
        <h2>{empty ? "从一篇文章开始" : "打开资料，读到哪里记到哪里"}</h2>
        <p>{empty ? "粘贴笔记或上传长文，提取重点，做成可追溯的复习卡。" : "在工作台选中段落，下次就可以从这里继续学习。"}</p>
        {empty && <div className="tools">
          <Button type="primary" onClick={() => setLibraryOpen(true)}>试读内置长文 <ArrowRightOutlined /></Button>
          <Button type="link" loading={uploading} onClick={() => uploadFile(new File([sampleText], "间隔复习示例.txt"), "import")
            .catch(e => message.error(errMsg(e)))}>导入示例问答</Button>
        </div>}
      </div>
      <Landscape />
    </section>}

    {account.guest_expires_at && <div className="guest-notice">
      体验有效至 {new Date(account.guest_expires_at).toLocaleDateString("zh-CN")}，注册可保留资料和学习记录。
    </div>}
    <section className="shelf">
      <div className="row filters">
        <div className="tools">
          <Select aria-label="资料分类" style={{width: 145}} value={deck ?? -1} onChange={v => { setDeck(v < 0 ? undefined : v); setPage(1); }}
            options={[{label:"全部分类", value:-1}, ...categories.map(d => ({label:d.name, value:d.id}))]} />
          <Button type="text" title="新建分类" aria-label="新建分类" icon={<PlusOutlined />} onClick={() => editDeck()}>新建分类</Button>
          {current && <>
            <Button type="text" aria-label="重命名分类" title="重命名分类" icon={<EditOutlined />} onClick={() => editDeck(current)} />
            <Popconfirm title="删除分类？其中的资料会移到未分类。" onConfirm={() =>
              change(() => client.delete("/decks/" + deck), () => {setDeck(undefined); setPage(1);})}>
              <Button type="text" title="删除分类" aria-label="删除分类" icon={<DeleteOutlined />} />
            </Popconfirm>
          </>}
        </div>
        <div className="tools search">
          <Input allowClear maxLength={255} placeholder="搜索资料名称" prefix={<SearchOutlined />} value={query}
            onChange={e => {setQuery(e.target.value); setPage(1);}} />
          <Select aria-label="处理状态" value={state} onChange={v => {setState(v); setPage(1);}}
            options={[{value:"", label:"全部状态"},{value:"done",label:"已完成"},{value:"active",label:"处理中"},{value:"failed",label:"失败"},{value:"cancelled",label:"已取消"}]} />
        </div>
      </div>
      <Spin spinning={loading}>
        {failed ? <Button onClick={refresh}>重新加载</Button> : !list.length && !loading ?
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={filtered ? "没有符合条件的资料" : "添加资料后，原文和卡片会显示在这里"}>
            {filtered && <Button onClick={() => {setQuery(""); setDeck(undefined); setState(""); setPage(1);}}>清除筛选</Button>}
          </Empty> :
          list.map(doc => {
            const event = progress[doc.id]?.attempt === doc.attempt ? progress[doc.id] : undefined;
            const stage = ["done", "failed", "cancelled"].includes(doc.status) ? doc.status : event?.stage ?? doc.status;
            const tag = STATUS_TAG[stage];
            const filename = doc.status === "done" ? <Link to={destination(doc)}>{doc.filename}</Link> : doc.filename;
            return <article className="doc-row" key={doc.id}>
              <span className={`format ${doc.file_type}`}>{doc.file_type.toUpperCase()}</span>
              <div className="doc-info">
                <strong>{filename}</strong>
                <small>{MODES.find(m => m.key === doc.mode)?.title} · {doc.char_count.toLocaleString()} 字符 · {doc.card_count} 张卡片</small>
                {doc.attempt > 1 && <small>第 {doc.attempt} 次处理</small>}
                {doc.error_msg && <div className="error">{doc.error_msg}</div>}
                {stage === "generating" && !!event?.total &&
                  <Progress size="small" percent={Math.round((event.done ?? 0) / event.total * 100)} status="active" />}
              </div>
              <span className="category"><FolderOutlined /> {categories.find(c => c.id === (doc.deck_id ?? 0))?.name}</span>
              <Tag bordered={false} color={tag?.color}>{tag?.text || stage}</Tag>
              <div className="tools doc-actions">
                {doc.status !== "done" && (["failed","cancelled"].includes(doc.status)
                  ? <Button type="link" size="small" onClick={() => change(() => client.post("/documents/" + doc.id + "/retry"), () => {
                      setState(""); setPage(1);
                    })}>重试</Button>
                  : <Popconfirm title="停止这次处理？正在执行的请求结束后生效。" onConfirm={() =>
                      change(() => client.post("/documents/" + doc.id + "/cancel"))}>
                      <Button type="text" size="small">取消</Button>
                    </Popconfirm>)}
                {doc.status === "done" && <Link to={destination(doc)}>打开 <ArrowRightOutlined /></Link>}
                <Dropdown trigger={["click"]} menu={{items: [
                  {key:"move", label:"移动到分类", children:categories.map(c => ({
                    key:String(c.id), label:c.name, disabled:c.id === (doc.deck_id ?? 0),
                    onClick:() => change(() => client.patch(`/documents/${doc.id}/deck`, {deck_id:c.id || null})),
                  }))},
                  {key:"delete", danger:true, label:"删除资料", onClick:() => Modal.confirm({
                    title:"删除资料、卡片及其复习记录？", content:doc.filename, okText:"删除", cancelText:"取消",
                    okButtonProps:{danger:true}, onOk:() => change(() => client.delete("/documents/" + doc.id)),
                  })},
                ]}}>
                  <Button type="text" aria-label="资料操作" icon={<MoreOutlined />} />
                </Dropdown>
              </div>
            </article>;
          })}
      </Spin>
      {(page > 1 || hasNext) && <div className="tools pager">
        <Button disabled={page === 1 || loading} onClick={() => setPage(page - 1)}>上一页</Button>
        第 {page} 页<Button disabled={!hasNext || loading} onClick={() => setPage(page + 1)}>下一页</Button>
      </div>}
    </section>
    {libraryOpen && <Library close={() => setLibraryOpen(false)} list={list} upload={uploadFile} deck={deck} />}
    {(open || startAI) && <ImportDialog startAI={startAI} account={account} onAccount={onAccount} close={closeImport} decks={decks} selected={deck} upload={uploadFile} loading={uploading} />}
    {editing && <Modal title={editing.id ? "重命名分类" : "新建分类"} open onCancel={() => setEditing(undefined)}
      okButtonProps={{disabled: !name.trim()}} onOk={() => change(() => editing.id
        ? client.patch("/decks/" + editing.id, {name}) : client.post("/decks", {name}), () => setEditing(undefined))}>
      <Input autoFocus maxLength={100} placeholder="分类名称" value={name} onChange={e => setName(e.target.value)} />
    </Modal>}
  </>;
}
