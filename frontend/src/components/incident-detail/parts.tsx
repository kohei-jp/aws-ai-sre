import Link from "next/link";
import type { ReactNode } from "react";

import { formatCount } from "@/lib/format";
import { labelOf } from "@/lib/labels";
import type { Incident } from "@/lib/types";

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export const PANEL = "min-w-0 rounded-lg border border-slate-200 bg-white p-4";

/** JumpLink の移動先に付ける。移動するとフォーカスが当たり、枠が強調される。 */
export const JUMP_TARGET = "scroll-mt-4 focus:ring-2 focus:ring-blue-700 focus:outline-none";

/** 項目名と値の一覧。値が null なら — を表示する。 */
export function Fields({ items }: { items: Record<string, ReactNode> }) {
  return (
    <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[max-content_1fr]">
      {Object.entries(items).map(([name, value]) => (
        <div key={name} className="min-w-0 sm:contents">
          <dt className="text-slate-600">{name}</dt>
          <dd className="min-w-0 wrap-anywhere">{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 要点と調査の情報の両方で使う、アラームの項目。 */
export function alarmFields(trigger: Incident["trigger"]): Record<string, string | null> {
  const metric = [trigger.namespace, trigger.metric_name].filter((name) => name !== null);
  return {
    アラーム名: trigger.alarm_name,
    アラームの種類: labelOf("alarmType", trigger.alarm_type),
    メトリクス: metric.join(" ") || null,
    式: trigger.expression,
    しきい値: trigger.threshold === null ? null : formatCount(trigger.threshold),
    比較方法: trigger.comparison,
    "発火の理由 (文中の時刻は UTC)": trigger.reason,
  };
}

/**
 * 同じ画面にある証拠や原因候補へのリンク。リンク先は id が ID と同じ要素。
 *
 * ただの a 要素にすると、別の画面へ進んだ後に「戻る」を押しても、詳細画面が表示されない。
 * 履歴に Next.js の情報が残らないためである。
 */
export function JumpLink(props: { id: string; className: string; children: ReactNode }) {
  return (
    <Link
      href={`#${props.id}`}
      className={props.className}
      onNavigate={() => document.getElementById(props.id)?.focus({ preventScroll: true })}
    >
      {props.children}
    </Link>
  );
}

export function IdLinks({ ids }: { ids: string[] }) {
  return (
    <span className="inline-flex flex-wrap gap-2">
      {ids.map((id) => (
        <JumpLink
          key={id}
          id={id}
          className="rounded bg-slate-100 px-1.5 font-mono text-xs leading-6 text-blue-800 hover:underline"
        >
          {id}
        </JumpLink>
      ))}
    </span>
  );
}

export function Muted({ children }: { children: ReactNode }) {
  return <p className="text-sm text-slate-600">{children}</p>;
}
