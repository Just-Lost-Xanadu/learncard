import VirtualPane, { type PaneHandle } from "../components/VirtualPane";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Checkbox, Button, Empty, Input, Modal, Popconfirm, Segmented, Spin, message } from "antd";
import { StarFilled, StarOutlined, ArrowLeftOutlined, DeleteOutlined, DownOutlined, EditOutlined, PlusOutlined, SearchOutlined, UpOutlined } from "@ant-design/icons";
import { client, errMsg, type CardItem, type DocumentItem } from "../api/client";

interface ChunkItem { id: number; idx: number; content: string; is_table: boolean }
interface Draft { id?: number; chunk: number; question: string; answer: string }

const Passage = memo(function Passage({ text, term }: { text: string; term: string }) {
  const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const pattern = term ? new RegExp(`(${escaped})`, "ig") : null;
  return <>{text.split("\n").map((line, i) => {
    const title = /^#{1,6}\s+/.test(line);
    const value = title ? line.replace(/^#{1,6}\s+/, "") : line;
    return <span key={i} className={title ? "chapter" : undefined}>
      {i > 0 && "\n"}{pattern ? value.split(pattern).map((part, j) => j % 2 ? <mark key={j}>{part}</mark> : part) : value}
    </span>;
  })}</>;
});

export default function Workbench() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const base = "/documents/" + id;
  const [doc, setDoc] = useState<DocumentItem>();
  const [chunks, setChunks] = useState<ChunkItem[]>([]);
  const [cards, setCards] = useState<CardItem[]>([]);
  const [kind, setKind] = useState("qa");
  const [activeChunk, setChunk] = useState<number>();
  const [activeCard, setCard] = useState<number>();
  const [loading, setLoading] = useState(true);
  const [draft, setDraft] = useState<Draft>();
  const [selected, setSelected] = useState<number[]>([]);
  const [saving, setSaving] = useState(false);
  const [size, setSize] = useState(16);
  const [query, setQuery] = useState("");
  const [selection, setSelection] = useState<{chunk:number; text:string}>();
  const source = useRef<PaneHandle>(null);
  const stack = useRef<PaneHandle>(null);
  const opening = useRef(false);
  const numbers = useMemo(() => new Map(chunks.map(c => [c.id, c.idx + 1])), [chunks]);
  const visible = useMemo(() => cards.filter(c => c.kind === kind), [cards, kind]);
  const term = query.trim();

  const searched = useRef("");
  const results = useMemo(() => term ? chunks.filter(c => c.content.toLowerCase().includes(term.toLowerCase())) : [], [term, chunks]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    setDoc(undefined); setSelection(undefined); setDraft(undefined);
    setSelected([]); setQuery("");
    Promise.all([client.get<DocumentItem>(base, {signal}), client.get<ChunkItem[]>(base + "/chunks", {signal}),
      client.get<CardItem[]>(base + "/cards", {signal})]).then(([d, c, cs]) => {
      if (signal.aborted) return;
      setDoc(d.data); setChunks(c.data); setCards(cs.data);
      const preferred = cs.data.some(x => x.kind === "qa") || !cs.data.length ? "qa" : "outline";
      setKind(preferred);
      const initial = c.data.find(x => x.id === Number(params.get("chunk"))) ?? c.data[0];
      setChunk(initial?.id);
      setCard(cs.data.find(x => x.kind === preferred && x.source_chunk_id === initial?.id)?.id);
      opening.current = true;
    }).catch(error => { if (!signal.aborted) message.error(errMsg(error)); })
      .finally(() => {if (!signal.aborted) setLoading(false);});
    return () => controller.abort();
  }, [base, params]);

  useEffect(() => {
    if (loading || !activeChunk) return;
    if (opening.current) {
      source.current?.jump(activeChunk);
      if (activeCard) stack.current?.jump(activeCard);
      opening.current = false;
    }
    client.put(base + "/position", {chunk_id:activeChunk}).catch(() => message.warning("阅读位置未保存"));
  }, [base, loading, activeChunk]);

  function focusChunk(chunk: number, jump = false) {
    const linked = visible.find(c => c.source_chunk_id === chunk);
    setChunk(chunk); setCard(linked?.id);
    if (jump) source.current?.jump(chunk);
    if (linked) stack.current?.jump(linked.id);
  }
  function focusCard(card: CardItem) {
    setCard(card.id);
    if (card.source_chunk_id) {
      setChunk(card.source_chunk_id);
      source.current?.jump(card.source_chunk_id);
    }
  }
  function find(delta: number) {
    if (!results.length) return;
    const idx = searched.current === term ? results.findIndex(c => c.id === activeChunk) : -1;
    searched.current = term;
    const start = delta > 0 ? 0 : results.length - 1;
    focusChunk(results[idx < 0 ? start : (idx + delta + results.length) % results.length].id, true);
  }
  function selectText() {
    const range = window.getSelection();
    const text = range?.toString().trim();
    if (!range || !text || !range.rangeCount) { setSelection(undefined); return; }
    const node = range.getRangeAt(0).commonAncestorContainer;
    const block = (node instanceof Element ? node : node.parentElement)?.closest<HTMLElement>(".passage");
    if (!block) { setSelection(undefined); message.info("请在同一段内选取文字"); return; }
    const chunk = Number(block.dataset.id);
    setSelection({chunk, text}); focusChunk(chunk);
  }
  async function save() {
    if (!draft || saving) return;
    setSaving(true);
    const payload = {question:draft.question, answer:draft.answer};
    try {
      if (draft.id) {
        const {data} = await client.patch<CardItem>("/cards/" + draft.id, payload);
        setCards(old => old.map(c => c.id === data.id ? data : c));
      } else {
        const {data} = await client.post<CardItem>(base + "/cards", {...payload, chunk_id:draft.chunk});
        setCards(old => [...old, data]); setKind("qa"); focusCard(data);
        requestAnimationFrame(() => stack.current?.jump(data.id));
      }
      setDraft(undefined); setSelection(undefined); message.success("已保存");
    } catch (error) { message.error(errMsg(error)); }
    finally { setSaving(false); }
  }
  async function remove(card: CardItem) {
    try {
      await client.delete("/cards/" + card.id);
      setCards(old => old.filter(c => c.id !== card.id));
      setSelected(old => old.filter(id => id !== card.id));
      if (card.id === activeCard) setCard(undefined);
    } catch (error) { message.error(errMsg(error)); }
  }
  async function enroll(ids:number[], active:boolean) {
    if (!ids.length || saving) return;
    setSaving(true);
    try {
      await client.put(base + "/enrollment", {card_ids:ids, active});
      const {data} = await client.get<CardItem[]>(base + "/cards");
      setCards(data); setSelected([]);
      message.success(active ? "已加入复习计划" : "已暂停，原有复习间隔保留");
    } catch (error) { message.error(errMsg(error)); }
    finally { setSaving(false); }
  }

  async function favorite(card: CardItem) {
    try {
      const {data} = await client.put<CardItem>("/cards/" + card.id + "/favorite", {favorite:!card.favorite});
      setCards(old => old.map(c => c.id === data.id ? data : c));
    } catch (error) { message.error(errMsg(error)); }
  }

  async function download() {
    try {
      const {data} = await client.get(base + "/outline.md", {responseType:"text"});
      const url = URL.createObjectURL(new Blob([data], {type:"text/markdown;charset=utf-8"}));
      const link = document.createElement("a");
      link.href = url; link.download = `outline-${id}.md`; link.click(); URL.revokeObjectURL(url);
    } catch (error) { message.error(errMsg(error)); }
  }

  if (loading) return <Spin className="loading" />;
  if (!doc) return <Link to="/documents">返回资料库</Link>;
  const pending = visible.filter(c => c.kind === "qa" && !c.next_review_at);
  const qa = cards.filter(c => c.kind === "qa").length;
  return <>
    <div className="work-head">
      <Link to="/documents"><ArrowLeftOutlined /> 资料库</Link>
      <h2>{doc.filename}</h2>
      <small>{doc.char_count.toLocaleString()} 字符 · {chunks.length} 段</small>
    </div>
    {pending.length > 0 && <div className="row plan-bar">
      <Checkbox checked={selected.length === pending.length} indeterminate={!!selected.length && selected.length < pending.length}
        onChange={e => setSelected(e.target.checked ? pending.map(c => c.id) : [])}>
        全选待确认卡片（{pending.length}）
      </Checkbox>
      <small>可先编辑，未勾选的卡片留在工作台</small>
      <Button type="primary" disabled={!selected.length} loading={saving} onClick={() => enroll(selected, true)}>
        加入复习（{selected.length}）
      </Button>
    </div>}
    <div className="work">
      <section className="panel">
        <div className="row panel-head">
          <strong>原文</strong>
          <div className="tools">
            <Input aria-label="搜索原文" value={query} onChange={e => { searched.current = ""; setQuery(e.target.value); }} allowClear
              prefix={<SearchOutlined />} placeholder="搜索原文" onPressEnter={() => find(1)} maxLength={80} />
            {term ? <>
              <small>{results.length} 段</small>
              <Button aria-label="上一个匹配段" type="text" icon={<UpOutlined />} disabled={!results.length} onClick={() => find(-1)} />
              <Button aria-label="下一个匹配段" type="text" icon={<DownOutlined />} disabled={!results.length} onClick={() => find(1)} />
            </> : <Button title="切换字号" onClick={() => setSize(size === 20 ? 14 : size + 2)}>Aa {size}</Button>}
          </div>
        </div>
        <VirtualPane paneRef={source} items={chunks} estimate={320} fontSize={size} onSelectText={selectText}>
          {c => <div key={c.id} data-id={c.id} className={`passage ${activeChunk === c.id ? "active" : ""}`}
            onClick={() => { if (!window.getSelection()?.toString()) {setSelection(undefined); focusChunk(c.id);} }}>
            <button className="anchor" onClick={() => focusChunk(c.id)}>第 {c.idx + 1} 段 {c.is_table && " · 含表格"}</button>
            <div><Passage text={c.content} term={term} /></div>
          </div>}
        </VirtualPane>
      </section>
      <section className="panel">
        <div className="row panel-head">
          <Segmented value={kind} onChange={v => {
            setKind(v); const match = cards.find(c => c.kind === v && c.source_chunk_id === activeChunk);
            setCard(match?.id); if (match) requestAnimationFrame(() => stack.current?.jump(match.id));
          }} options={[{label:`卡片 ${qa}`, value:"qa"}, ...(cards.length > qa ? [{label:`结构 ${cards.length - qa}`, value:"outline"}] : [])]} />
          {kind === "outline" ? <Button onClick={download}>导出大纲</Button> :
            <Button type="primary" icon={<PlusOutlined />} disabled={!activeChunk} onClick={() => {
              if (!activeChunk) return;
              setDraft({chunk:activeChunk, question:"", answer:selection?.chunk === activeChunk ? selection.text :
                chunks.find(c => c.id === activeChunk)?.content.slice(0, 10000) || ""});
            }}>{selection?.chunk === activeChunk ? "选文制卡" : "段落制卡"}</Button>}
        </div>
        {!visible.some(c => c.source_chunk_id === activeChunk) && <div className="notice">当前段落暂无关联条目。选中原文后可手动制卡。</div>}
        {!visible.length && <Empty description="还没有卡片，可从原文选择重点" />}
        <VirtualPane paneRef={stack} items={visible} estimate={180} className="stack">
          {c => <article key={c.id} data-id={c.id}
            className={`note ${activeCard === c.id ? "active" : ""}`}>
            {c.kind === "qa" && <div className="row note-actions">
              {!c.next_review_at ? <Checkbox checked={selected.includes(c.id)} onChange={e =>
                setSelected(old => e.target.checked ? [...old,c.id] : old.filter(id => id !== c.id))}>待确认</Checkbox>
                : <Button type="text" size="small" disabled={saving} onClick={() => enroll([c.id],c.paused)}>
                    {c.paused ? "恢复复习" : "暂停复习"}
                  </Button>}
              <Button size="small" type="text" aria-label={c.favorite ? "取消收藏" : "收藏卡片"} onClick={() => favorite(c)}
                icon={c.favorite ? <StarFilled style={{color:"#d18c25"}} /> : <StarOutlined />} />
            </div>}
            <button className="content" onClick={() => focusCard(c)}>
              <strong>{c.question}</strong>
              <span>{c.answer}</span>
            </button>
            <div className="row">
              <button className="anchor" onClick={() => focusCard(c)}>
                {c.source_chunk_id && `原文 · 第 ${numbers.get(c.source_chunk_id)} 段`}{c.edited_by_user && " · 已编辑"}
              </button>
              <div>
                <Button type="text" aria-label="编辑卡片" icon={<EditOutlined />} onClick={() => setDraft({id:c.id,chunk:c.source_chunk_id ?? 0,question:c.question,answer:c.answer})} />
                <Popconfirm title="删除卡片及复习记录？" onConfirm={() => remove(c)}>
                  <Button type="text" aria-label="删除卡片" icon={<DeleteOutlined />} />
                </Popconfirm>
              </div>
            </div>
          </article>}
        </VirtualPane>
      </section>
    </div>
    {draft && <Modal open title={draft.id ? "编辑卡片" : `新增卡片 · 原文第 ${numbers.get(draft.chunk)} 段`}
      onCancel={() => setDraft(undefined)} onOk={save} confirmLoading={saving} okText="保存"
      okButtonProps={{disabled: !draft.question.trim() || !draft.answer.trim()}}>
      <h3>问题</h3>
      <Input.TextArea value={draft.question} rows={2} onChange={e => setDraft({...draft,question:e.target.value})} />
      <h3>答案</h3>
      <Input.TextArea value={draft.answer} rows={6} onChange={e => setDraft({...draft,answer:e.target.value})} />
    </Modal>}
  </>;
}
