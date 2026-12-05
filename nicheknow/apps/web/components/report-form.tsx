"use client";

import type { FormEvent } from "react";
import { useState } from "react";
import Link from "next/link";

import { submitReport } from "@/lib/me";

const REASONS = [
  { value: "wrong", label: "信息有误（时间、地点、主办方等）" },
  { value: "expired", label: "信息已过期 / 活动已结束" },
  { value: "duplicate", label: "重复发布" },
  { value: "copyright", label: "涉及版权或隐私" },
  { value: "other", label: "其他问题" },
] as const;

interface Props {
  itemId: string;
  itemTitle: string;
  initialReason?: string;
}

const REASON_VALUES: readonly string[] = REASONS.map((r) => r.value);

export function ReportForm({ itemId, itemTitle, initialReason }: Props) {
  const [reason, setReason] = useState<string>(() =>
    initialReason && REASON_VALUES.includes(initialReason) ? initialReason : "wrong",
  );
  const [detail, setDetail] = useState("");
  const [contact, setContact] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState("");

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const report = await submitReport({
        itemId,
        reason: reason as "wrong" | "expired" | "duplicate" | "copyright" | "other",
        detail: detail.trim(),
        contact: contact.trim(),
      });
      setDone(report.id);
    } catch {
      setError("提交失败，请稍后重试。");
    } finally {
      setSubmitting(false);
    }
  };

  if (done) {
    return (
      <div className="report-done">
        <p>
          <strong>已收到你的反馈</strong>
        </p>
        <p className="muted">
          受理编号：<code>{done}</code>。我们会在 48 小时内核实；若信息确有问题会先下架再修正。
        </p>
        <p>
          <Link className="btn btn-primary" href="/">
            返回首页
          </Link>
        </p>
      </div>
    );
  }

  return (
    <form className="report-form" onSubmit={onSubmit}>
      <p className="muted">
        你正在反馈：<strong>{itemTitle}</strong>
        <span className="report-id">（{itemId}）</span>
      </p>

      <fieldset>
        <legend>问题类型</legend>
        {REASONS.map((option) => (
          <label key={option.value} className="radio-row">
            <input
              type="radio"
              name="reason"
              value={option.value}
              checked={reason === option.value}
              onChange={() => setReason(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </fieldset>

      <label className="field">
        <span>补充说明（选填）</span>
        <textarea
          value={detail}
          onChange={(event) => setDetail(event.target.value)}
          rows={4}
          maxLength={500}
          placeholder="方便的话，说明具体哪里不对，例如：时间是 12 月 9 日而不是 10 日。"
        />
      </label>

      <label className="field">
        <span>联系方式（选填，便于回访）</span>
        <input
          value={contact}
          onChange={(event) => setContact(event.target.value)}
          placeholder="邮箱或手机号"
          maxLength={64}
        />
      </label>

      {error && <p className="form-error">{error}</p>}

      <button className="btn btn-primary" type="submit" disabled={submitting}>
        {submitting ? "提交中…" : "提交反馈"}
      </button>
      <p className="muted small">
        我们只处理「内容是否准确」相关问题；版权投诉请走 <Link href="/about#copyright">版权与下架</Link>。
      </p>
    </form>
  );
}
