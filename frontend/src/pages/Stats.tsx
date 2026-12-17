import { useEffect, useState } from "react";
import { Button, InputNumber, Modal, Progress, Spin, Tooltip, message } from "antd";
import { EditOutlined } from "@ant-design/icons";
import { Link } from "react-router-dom";
import ReactECharts from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { client, errMsg, type StatsOut } from "../api/client";

echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);

function Calendar({days}: {days: StatsOut["heatmap"]}) {
  const offset = (new Date(days[0].date + "T00:00:00Z").getUTCDay() + 6) % 7;
  const colors = ["#ecf1ee", "#c2e6d0", "#7fcca4", "#399c78", "#136554"];
  const weeks = Math.ceil((days.length + offset) / 7);
  const total = days.reduce((sum,d) => sum + d.reviewed, 0);
  return <section className="panel metric activity">
    <div className="row"><h2>学习热力图</h2><small>近 26 周 · 复习 {total} 张次</small></div>
    <div className="calendar" style={{gridTemplateColumns:`24px repeat(${weeks}, minmax(0, 1fr))`}}>
      {["一","三","五","日"].map((label,i) =>
        <small key={label} style={{gridColumn:1, gridRow:2 + i*2}}>{label}</small>)}
      {days.map((d,i) => {
        const column = Math.floor((i + offset) / 7) + 2;
        const n = d.reviewed;
        const label = `${d.date} · ${n} 张次`;
        const shade = n === 0 ? 0 : n < 5 ? 1 : n < 10 ? 2 : n < 20 ? 3 : 4;
        return <Tooltip key={d.date} title={label} trigger={["hover","click"]}>
          <span aria-label={label} style={{gridColumn:column,gridRow:2 + (i + offset) % 7,background:colors[shade]}} />
        </Tooltip>;
      })}
      {days.map((d,i) => d.date.endsWith("-01") && i < days.length - 8 &&
        <small key={d.date} style={{gridColumn:`${Math.floor((i+offset)/7)+2} / span 2`, gridRow:1}}>
          {Number(d.date.slice(5,7))}月
        </small>)}
    </div>
    <div className="row">
      <small>活跃 {days.filter(d => d.reviewed > 0).length} 天</small>
      <small className="scale">少 {colors.map(color => <i key={color} style={{background:color}} />)} 多</small>
    </div>
  </section>;
}

export default function Stats() {
  const [data, setData] = useState<StatsOut>();
  const [loading, setLoading] = useState(true);
  const [goal, setGoal] = useState<number | null>(20);
  const [editing, setEditing] = useState(false);

  async function load() {
    setLoading(true);
    try { setData((await client.get<StatsOut>("/stats")).data); }
    catch (error) { message.error(errMsg(error)); }
    finally { setLoading(false); }
  }
  useEffect(() => { load(); }, []);
  if (loading) return <Spin className="loading"/>;
  if (!data) return <Button onClick={load}>重新加载统计</Button>;

  const today = data.daily[data.daily.length - 1].reviewed;
  const percent = Math.min(100, Math.floor(100 * today / data.daily_goal));
  const groups = [
    ["未学习", data.unseen, "#b8c8c1"], ["学习中 · 1–6 天", data.learning, "#e6ac4e"],
    ["巩固中 · 7–20 天", data.consolidating, "#69b798"], ["已掌握 · 21 天以上", data.mastered, "#166953"],
  ] as const;
  const option = {
    tooltip: {trigger:"axis"}, grid:{left:32,right:20,top:24,bottom:30},
    xAxis:{type:"category", data:data.daily.map(d => d.date.slice(5)), axisLine:{lineStyle:{color:"#d7e2da"}}, axisLabel:{color:"#61766e"}},
    yAxis:{type:"value", minInterval:1, splitLine:{lineStyle:{color:"#edf2ef"}}},
    series:[{type:"line", data:data.daily.map(d => d.reviewed), itemStyle:{color:"#21765a"}, symbolSize:7, areaStyle:{opacity:.09}}],
  };
  return <>
    <div className="row page-head"><h1>学习统计</h1><Link to="/review">去复习 →</Link></div>
    <div className="metrics">
      <section className="panel metric goal">
        <div className="row"><h2>今日学习目标</h2><Button type="text" icon={<EditOutlined />} onClick={() => {setGoal(data.daily_goal); setEditing(true);}}>调整</Button></div>
        <Progress type="circle" size={134} strokeColor="#21765a" trailColor="#dcebe1" percent={percent} format={() => `${percent}%`} />
        <strong>已复习 {today} / {data.daily_goal} 张</strong>
        <small>{percent === 100 ? "今天的目标已达成" : `还差 ${data.daily_goal - today} 张达标`}</small>
        <div className="row"><span>连续学习 {data.streak_days} 天</span><span>待复习 {data.due_today} 张</span></div>
      </section>
      <Calendar days={data.heatmap} />
      <section className="panel metric">
        <div className="row"><h2>掌握度分布</h2><small>共 {data.total_cards} 张</small></div>
        <div className="bars">{groups.map(([name,n,color]) => <span key={name} style={{background:color, width:`${n / (data.total_cards || 1) * 100}%`}} />)}</div>
        {groups.map(([name,n,color]) => <div className="row key" key={name}><span><i style={{background:color}} />{name}</span>{n} 张</div>)}
        <small>按下次复习的间隔天数划分</small>
      </section>
      <section className="panel metric"><h2>近 7 天复习量</h2>
        <ReactECharts echarts={echarts} option={option} style={{height:228}} />
      </section>
    </div>
    <Modal title="设置每日复习目标" open={editing} onCancel={() => setEditing(false)}
      okButtonProps={{disabled: !goal || goal < 1 || goal > 500}} onOk={async () => {
        if (!goal) return;
        try {
          await client.put("/stats/goal", {daily_goal:goal});
          setData({...data,daily_goal:goal}); setEditing(false);
        } catch (error) { message.error(errMsg(error)); }
      }}>
      <p>每天计划复习多少张卡片？目标不影响复习排期。</p>
      <InputNumber min={1} max={500} precision={0} value={goal} onChange={setGoal} aria-label="每日复习目标" /> 张
    </Modal>
  </>;
}
