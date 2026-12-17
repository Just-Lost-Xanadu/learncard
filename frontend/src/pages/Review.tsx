import { useEffect, useRef, useState } from "react";
import { Button, Select, Progress, Spin, message } from "antd";
import { CheckCircleFilled, FullscreenExitOutlined, FullscreenOutlined, ReadOutlined } from "@ant-design/icons";
import { Link } from "react-router-dom";
import { client, errMsg, type CardItem } from "../api/client";

const ratings = [
  [0, "完全忘记"], [2, "模糊"], [3, "一般"], [4, "良好"], [5, "简单"]
] as const;

export default function Review() {
  type Option = {id:number; name:string};
  const [scopes, setScopes] = useState<{documents:Option[]; decks:Option[]}>({documents:[],decks:[]});
  const [scope, setScope] = useState("all");
  const [filter, setFilter] = useState("all");
  const [limit, setLimit] = useState(30);
  const [loading, setLoading] = useState(true);
  const [queue, setQueue] = useState<CardItem[]>([]);
  const [due, setDue] = useState(0);
  const [results, setResults] = useState<number[]>([]);
  const [revealed, setRevealed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [focus, setFocus] = useState(false);
  const [failed, setFailed] = useState(false);
  const lock = useRef(false);
  const request = useRef(0);
  const done = results.length;
  const card = queue[done];

  async function load() {
    const version = ++request.current;
    setLoading(true);
    const [type, id] = scope.split(":");
    const params = {limit, document_id:type === "doc" ? id : undefined, deck_id:type === "deck" ? id : undefined,
      favorites:filter === "favorites", difficult:filter === "difficult"};
    try {
      const { data } = await client.get<{cards:CardItem[]; due_total:number}>("/review/next", {params});
      if (version !== request.current) return;
      setQueue(data.cards); setDue(data.due_total); setRevealed(false); setResults([]); setFailed(false);
    } catch (error) {
      if (version === request.current) { setFailed(true); message.error(errMsg(error)); }
    } finally { if (version === request.current) setLoading(false); }
  }
  useEffect(() => { load(); }, [scope, filter, limit]);
  useEffect(() => {
    client.get("/review/scopes").then(r => setScopes(r.data)).catch(error => message.error(errMsg(error)));
  }, []);

  async function rate(rating: number) {
    if (!card || !revealed || lock.current) return;
    lock.current = true;
    setSaving(true);
    try {
      await client.post("/review/submit", {card_id:card.id, rating});
      setDue(n => Math.max(0, n - 1));
      setResults(old => [...old, rating]); setRevealed(false);
    } catch (error) { message.error(errMsg(error)); await load(); }
    finally { lock.current = false; setSaving(false); }
  }

  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (event.key === "Escape") { setFocus(false); return; }
      if (!card || loading || saving || failed || event.ctrlKey || event.altKey || event.metaKey || event.repeat ||
          (event.target as HTMLElement)?.closest("input, textarea, select, [contenteditable=true]")) return;
      if (!revealed && event.code === "Space" && !(event.target as HTMLElement)?.closest("a,button")) {
        event.preventDefault(); setRevealed(true);
      } else if (revealed && /^[1-5]$/.test(event.key)) {
        event.preventDefault(); rate(ratings[Number(event.key) - 1][0]);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  if (loading) return <Spin className="loading" />;
  if (failed) return <Button onClick={load}>重新加载复习队列</Button>;
  return <div className={focus ? "focus" : ""}><section className="review">
    <div className="row page-head">
      <h1>今日复习</h1>
      <Button icon={focus ? <FullscreenExitOutlined /> : <FullscreenOutlined />} onClick={e => {e.currentTarget.blur(); setFocus(!focus);}}>
        {focus ? "退出专注" : "专注模式"}
      </Button>
    </div>
    {!focus && <div className="tools scope-bar">
      <Select value={scope} disabled={saving} onChange={setScope} aria-label="复习范围" showSearch optionFilterProp="label"
        options={[
          {value:"all",label:"全部资料"},
          {label:"按分类", options:[{value:"deck:0",label:"未分类"}, ...scopes.decks.map(d => ({value:"deck:"+d.id,label:d.name}))]},
          {label:"按资料", options:scopes.documents.map(d => ({value:"doc:"+d.id,label:d.name}))},
        ]} />
      <Select value={filter} disabled={saving} onChange={setFilter} aria-label="复习筛选" options={[
        {value:"all",label:"全部到期"},{value:"favorites",label:"我的收藏"},{value:"difficult",label:"遗忘 ≥ 2 次"},
      ]} />
      <Select value={limit} disabled={saving} onChange={setLimit} aria-label="每轮数量"
        options={[5,10,20,30,50].map(n => ({value:n,label:"每轮 "+n+" 张"}))} />
    </div>}
    {card ? <>
      <div className="row"><small>本轮第 {done + 1} / {queue.length} 张</small><small>当前待复习 {due} 张</small></div>
      <Progress percent={100 * done / queue.length} showInfo={false} strokeColor="#28876b" size="small" />
      <article className="flash" key={card.id} aria-live="polite">
        <div className="kicker"><ReadOutlined /> {card.question.includes("____") ? "补全原文" : "回忆问题"}</div>
        <h2>{card.question}</h2>
        {revealed && <div className="answer"><div className="kicker">参考答案</div>
          <p>{card.answer}</p>
          <Link to={`/documents/${card.document_id}?chunk=${card.source_chunk_id ?? ""}`}>回看原文 ↗</Link>
        </div>}
      </article>
      {revealed ? <div className="ratings">{ratings.map(([value, label], i) =>
        <button disabled={saving} key={value} onClick={() => rate(value)}>
          <kbd>{i+1}</kbd>{label}
        </button>)}</div> :
        <Button type="primary" className="reveal" onClick={() => setRevealed(true)}>显示答案 <kbd>Space</kbd></Button>}
      <p className="hint">{revealed ? "按 1–5 评分并继续" : "先尝试回忆，按空格查看答案"}{focus && " · Esc 退出专注"}</p>
    </> : <div className="flash finish">
      <CheckCircleFilled />
      <h2>{done ? (due || scope !== "all" || filter !== "all" ? "本轮复习完成" : "今日复习完成") : "当前没有到期卡片"}</h2>
      {done ? <p>已复习 {done} 张 · 其中 {results.filter(n => n >= 3).length} 张评为一般或以上<br/>
        {due ? `还有 ${due} 张待复习，可以休息一下再继续。` : "下一次复习已按你的评分安排。"}</p> :
        <p>可切换筛选范围，或在工作台确认待加入的卡片。</p>}
      <div className="tools">
        {due ? <Button type="primary" onClick={load}>继续下一轮</Button> : <Link to="/documents">返回资料库</Link>}
        <Link to="/stats">查看学习统计 →</Link>
      </div>
    </div>}
  </section></div>;
}
