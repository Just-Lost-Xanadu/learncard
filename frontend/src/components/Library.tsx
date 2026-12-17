import { useEffect, useState } from "react";
import { Button, Modal, Segmented, Spin, message } from "antd";
import { errMsg, type DocumentItem } from "../api/client";

interface Material { id: string; title: string; count: number }
interface Props {
  close: () => void;
  list: DocumentItem[];
  upload: (file: File, mode: string, deck?: number) => Promise<void>;
  deck?: number;
}

export default function Library({close, list, upload, deck}: Props) {
  const [articles, setArticles] = useState(true);
  const [packs, setPacks] = useState<Material[]>([]);
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState(false);
  const folder = articles ? "/readings/" : "/materials/";
  const ext = articles ? ".md" : ".txt";
  useEffect(() => {
    let current = true;
    setFailed(false); setPacks([]);
    fetch(folder + "catalog.json").then(r => r.json()).then(items => {
      if (current) setPacks(items);
    }).catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [folder]);

  async function select(pack: Material) {
    setBusy(pack.id);
    try {
      const response = await fetch(folder + pack.id + ext);
      const text = (await response.text()).replace(/\r\n/g, "\n");
      if (!response.ok || (articles ? Array.from(text.trim()).length : text.split(/^问：/m).length - 1) !== pack.count)
        throw new Error("资料与目录不一致，请刷新后重试");
      await upload(new File([text], pack.title + ext), articles ? "extract" : "import", deck);
      close();
    } catch (error) { message.error(errMsg(error)); }
    finally { setBusy(""); }
  }

  return <Modal title="内置资料" open onCancel={() => !busy && close()} footer={null} width={570}>
    <Segmented disabled={!!busy} options={["长文阅读", "问答卡组"]} onChange={v => setArticles(v === "长文阅读")} />
    <p>{articles ? "从文章提取填空题，保留全文供对照阅读。" : "按原有问答导入，直接加入复习队列。"}</p>
    {failed ? <p>资料目录暂不可用，请关闭后重试。</p> : !packs.length && <Spin />}
    {packs.map(pack => {
      const exists = list.some(doc => doc.filename === pack.title + ext && doc.status === "done");
      return <div key={pack.id} className="row pack">
        <div>{pack.title}<small>{pack.count.toLocaleString()} {articles ? "字符" : "张卡片"}</small></div>
        <Button loading={busy === pack.id} disabled={!!busy || exists} onClick={() => select(pack)}>
          {exists ? "已导入" : "导入"}
        </Button>
      </div>;
    })}
    <p className="credits">{articles ? "Kubernetes 资料改编自 The Kubernetes Authors · CC BY 4.0"
      : "MDN Web Docs · Mozilla Contributors · CC BY-SA 4.0"} · <a href={folder + "sources.md"} download>来源与署名</a></p>
  </Modal>;
}
