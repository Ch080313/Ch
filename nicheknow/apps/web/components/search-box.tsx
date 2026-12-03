"use client";

import { CATEGORIES, CAMPUSES } from "@nicheknow/shared";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";

const HOT = ["讲座", "奖学金", "选课", "校车", "社团招新", "四六级", "简历", "大礼堂"];
const KEYWORDS = ["教务处", "国家奖学金", "助学金", "保研", "志愿者", "招聘会", "开题", "校医院"];
const RECENT_KEY = "nk:recent";
const MAX_RECENT = 4;

/**
 * 拼音 → 中文：与后端 app/search/pinyin.py 同一份词表（这里只放演示子集）。
 * 生产环境由索引里的 title_pinyin / title_initials 字段承担，前端不用维护词表。
 */
const PINYIN: ReadonlyArray<readonly [text: string, full: string, initials: string]> = [
  ["讲座", "jiangzuo", "jz"],
  ["奖学金", "jiangxuejin", "jxj"],
  ["国家奖学金", "guojiajiangxuejin", "gjjxj"],
  ["助学金", "zhuxuejin", "zxj"],
  ["九龙湖", "jiulonghu", "jlh"],
  ["四牌楼", "sipailou", "spl"],
  ["丁家桥", "dingjiaqiao", "djq"],
  ["选课", "xuanke", "xk"],
  ["校车", "xiaoche", "xc"],
  ["社团招新", "shetuanzhaoxin", "stzx"],
  ["简历", "jianli", "jl"],
  ["图书馆", "tushuguan", "tsg"],
  ["教务处", "jiaowuchu", "jwc"],
  ["招聘", "zhaopin", "zp"],
  ["保研", "baoyan", "by"],
  ["志愿者", "zhiyuanzhe", "zyz"],
  ["大礼堂", "dalitang", "dlt"],
  ["校医院", "xiaoyiyuan", "xyy"],
  ["体测", "tice", "tc"],
  ["军训", "junxun", "jx"],
];

const PINYIN_QUERY = /^[a-z0-9]+$/;

type Kind = "hot" | "category" | "campus" | "keyword" | "recent";

type Suggestion = { text: string; kind: Kind };

const KIND_LABEL: Record<Kind, string> = {
  hot: "热搜",
  category: "分类",
  campus: "校区",
  keyword: "词条",
  recent: "最近",
};

/** 站内固定词表：热词 → 分类名 → 校区名 → 常用词条。不依赖网络，输入即有反馈。 */
function buildPool(): Suggestion[] {
  const out: Suggestion[] = [];
  const seen = new Set<string>();
  const add = (text: string, kind: Kind) => {
    if (text && !seen.has(text)) {
      seen.add(text);
      out.push({ text, kind });
    }
  };
  HOT.forEach((t) => add(t, "hot"));
  CATEGORIES.forEach((c) => add(c.name, "category"));
  CAMPUSES.forEach((c) => add(c.name, "campus"));
  KEYWORDS.forEach((t) => add(t, "keyword"));
  return out;
}

function match(pool: Suggestion[], q: string, recents: string[]): Suggestion[] {
  const kw = q.trim().toLowerCase();
  const fresh = recents
    .filter((t) => !kw || t.toLowerCase().includes(kw))
    .map((text) => ({ text, kind: "recent" as Kind }));
  if (!kw) {
    return [...fresh, ...pool].slice(0, 8);
  }
  // 拼音输入（jiangzuo / jz）先还原成中文词条，再走常规匹配
  if (PINYIN_QUERY.test(kw)) {
    const py = PINYIN.filter(([, full, initials]) => full.startsWith(kw) || initials.startsWith(kw))
      .slice(0, 8)
      .map(([text]) => ({ text, kind: "keyword" as Kind }));
    if (py.length) return py;
  }
  const starts = pool.filter((s) => s.text.toLowerCase().startsWith(kw));
  const contains = pool.filter((s) => !s.text.toLowerCase().startsWith(kw) && s.text.toLowerCase().includes(kw));
  const merged = [...fresh, ...starts, ...contains];
  const seen = new Set<string>();
  return merged.filter((s) => (seen.has(s.text) ? false : (seen.add(s.text), true))).slice(0, 8);
}

interface Props {
  initial?: string;
  placeholder?: string;
}

export function SearchBox({ initial = "", placeholder = "搜索讲座、社团、奖学金、选课…" }: Props) {
  const router = useRouter();
  const listId = useId();
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const [q, setQ] = useState(initial);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [recents, setRecents] = useState<string[]>([]);

  const pool = useMemo(buildPool, []);
  const suggestions = useMemo(() => match(pool, q, recents), [pool, q, recents]);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(RECENT_KEY);
      if (raw) setRecents((JSON.parse(raw) as string[]).slice(0, MAX_RECENT));
    } catch {
      /* 隐私模式下 localStorage 不可用，忽略即可 */
    }
  }, []);

  useEffect(() => {
    const onDown = (event: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setOpen(false);
        setActive(-1);
      }
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  const remember = useCallback((text: string) => {
    const next = [text, ...recents.filter((t) => t !== text)].slice(0, MAX_RECENT);
    setRecents(next);
    try {
      window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
    } catch {
      /* 忽略写失败 */
    }
  }, [recents]);

  const go = useCallback(
    (text: string) => {
      const value = text.trim();
      setOpen(false);
      setActive(-1);
      if (value) {
        remember(value);
        setQ(value);
        router.push(`/search?q=${encodeURIComponent(value)}`);
      } else {
        router.push("/search");
      }
    },
    [remember, router],
  );

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) setOpen(true);
      setActive((i) => Math.min(i + 1, suggestions.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, -1));
    } else if (event.key === "Enter") {
      if (open && active >= 0 && suggestions[active]) {
        event.preventDefault();
        go(suggestions[active].text);
      }
    } else if (event.key === "Escape") {
      setOpen(false);
      setActive(-1);
    }
  };

  return (
    <div className="search-wrap" ref={wrapRef}>
      <form
        className="search-form"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          go(q);
        }}
      >
        <input
          name="q"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOpen(true);
            setActive(-1);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          enterKeyHint="search"
          role="combobox"
          aria-label="站内搜索"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        />
        <button type="submit">搜索</button>
      </form>

      {open && suggestions.length > 0 && (
        <ul className="suggest-panel" id={listId} role="listbox" aria-label="搜索建议">
          {suggestions.map((item, index) => (
            <li key={`${item.kind}-${item.text}`} id={`${listId}-${index}`} role="option" aria-selected={index === active}>
              <button
                type="button"
                className="suggest-item"
                data-active={index === active}
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActive(index)}
                onClick={() => go(item.text)}
              >
                <span className="suggest-text">{item.text}</span>
                <span className="suggest-kind" data-kind={item.kind}>
                  {KIND_LABEL[item.kind]}
                </span>
              </button>
            </li>
          ))}
          <li className="suggest-hint" aria-hidden>
            ↑↓ 选择 · Enter 搜索 · Esc 关闭
          </li>
        </ul>
      )}
    </div>
  );
}
