import { useCallback, useImperativeHandle, useLayoutEffect, useRef } from "react";
import type { ReactNode, Ref } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";

export interface PaneHandle {
  jump: (id: number) => void;
}

interface PaneProps<T> {
  items: readonly T[];
  paneRef: Ref<PaneHandle>;
  estimate: number;
  className?: string;
  fontSize?: number;
  onSelectText?: () => void;
  children: (item: T) => ReactNode;
}

// 非可视行没有 DOM 节点。按业务 ID 寻址，避免增删卡片后复用另一行的高度。
export default function VirtualPane<T extends {id: number}>({
  items, paneRef, estimate, className = "", fontSize, onSelectText, children,
}: PaneProps<T>) {
  const viewport = useRef<HTMLDivElement>(null);
  const list = useVirtualizer({
    count: items.length,
    getScrollElement: () => viewport.current,
    getItemKey: useCallback((index: number) => items[index].id, [items]),
    estimateSize: () => estimate,
    overscan: 4,
  });

  useImperativeHandle(paneRef, () => ({
    jump(id) {
      const index = items.findIndex(item => item.id === id);
      if (index >= 0) list.scrollToIndex(index, {align: "start"});
    },
  }), [list, items]);

  // 宽度或字号变化会让未挂载行的旧高度失效。重新测量时保留阅读锚点。
  useLayoutEffect(() => {
    const el = viewport.current!;
    let width = el.clientWidth;
    function reset() {
      const first = list.getVirtualItemForOffset(el.scrollTop)?.index;
      list.measure();
      if (first) list.scrollToIndex(first, {align: "start"});
    }
    reset();
    const observer = new ResizeObserver(() => {
      if (el.clientWidth === width) return;
      width = el.clientWidth;
      reset();
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [fontSize, list]);

  return <div ref={viewport} className={"pane " + className} style={{fontSize}}
    onMouseUp={onSelectText} onTouchEnd={onSelectText}>
    <div style={{height: list.getTotalSize(), position: "relative"}}>
      {list.getVirtualItems().map(row =>
        <div key={row.key} data-index={row.index} ref={list.measureElement}
          className="virtual-row" style={{transform: `translateY(${row.start}px)`}}>
          {children(items[row.index])}
        </div>
      )}
    </div>
  </div>;
}
