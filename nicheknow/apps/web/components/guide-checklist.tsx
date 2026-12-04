"use client";

import { useEffect, useState } from "react";

/**
 * 办事材料清单，可勾选、可跨次记住。
 *
 * 为什么放 localStorage 而不是后端：这些勾选是「我去办事前的私人核对表」，
 * 没有同步价值；写进账号体系反而要处理「谁看过我的材料」这种隐私问题。
 */
function storageKey(slug: string): string {
  return `nk:guide:${slug}`;
}

export function GuideChecklist({ slug, materials }: { slug: string; materials: string[] }) {
  const [done, setDone] = useState<boolean[]>(() => materials.map(() => false));
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(storageKey(slug));
      if (raw) {
        const saved = JSON.parse(raw) as unknown;
        if (Array.isArray(saved)) {
          setDone(materials.map((_, index) => Boolean(saved[index])));
        }
      }
    } catch {
      // 隐私模式 / 存储被禁：就当没勾过，功能仍然可用
    }
    setHydrated(true);
    // 只跟 slug 走：materials 是每次渲染的新数组，放进依赖会让 effect 反复跑
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug]);

  function toggle(index: number) {
    const next = done.map((value, current) => (current === index ? !value : value));
    setDone(next);
    try {
      window.localStorage.setItem(storageKey(slug), JSON.stringify(next));
    } catch {
      // 存不下也不影响当前页面
    }
  }

  const got = done.filter(Boolean).length;
  const all = materials.length > 0 && got === materials.length;

  return (
    <div className="checklist" data-hydrated={hydrated ? "1" : "0"}>
      <p className="checklist-count">
        已备 {got} / {materials.length}
        {all ? <span className="checklist-ready">　都齐了，可以出发</span> : null}
      </p>
      <ul className="checklist-list">
        {materials.map((material, index) => (
          <li key={`${index}-${material}`} className={done[index] ? "checklist-item checklist-done" : "checklist-item"}>
            <label>
              <input
                type="checkbox"
                checked={done[index] ?? false}
                onChange={() => toggle(index)}
                aria-label={`已备：${material}`}
              />
              <span>{material}</span>
            </label>
          </li>
        ))}
      </ul>
      <p className="checklist-hint">勾选只存在这台设备的浏览器里，不会上传。</p>
    </div>
  );
}
