export const MODES = [
  { key: "extract", title: "长文摘录", desc: "从正文抽取填空题" },
  { key: "import", title: "导入已有问答", desc: "保留问题和答案" },
  { key: "understand", title: "理解概念", desc: "概念、原理和因果" },
  { key: "exam", title: "备考复习", desc: "事实、定义和数字" },
  { key: "defense", title: "答辩准备", desc: "评审可能追问的问题" },
  { key: "glossary", title: "术语速查", desc: "术语与定义" },
  { key: "template", title: "结构模板", desc: "整篇提取章节骨架" },
];

export default function ModeSelect({ value, onChange }: { value: string; onChange: (mode: string) => void }) {
  return <div className="modes">{MODES.map((m) =>
    <button key={m.key} aria-pressed={m.key === value} onClick={() => onChange(m.key)}>
      {m.title}<small>{m.desc}</small>
    </button>)}</div>;
}
