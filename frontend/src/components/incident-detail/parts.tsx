import type { ReactNode } from "react";

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-3">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export const PANEL = "min-w-0 rounded-lg border border-slate-200 bg-white p-4";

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

/** 同じ画面にある証拠や原因候補へのリンク。リンク先は id が ID と同じ要素。 */
export function IdLinks({ ids }: { ids: string[] }) {
  return (
    <span className="inline-flex flex-wrap gap-2">
      {ids.map((id) => (
        <a
          key={id}
          href={`#${id}`}
          className="rounded bg-slate-100 px-1.5 font-mono text-xs leading-6 text-blue-800 hover:underline"
        >
          {id}
        </a>
      ))}
    </span>
  );
}

export function Muted({ children }: { children: ReactNode }) {
  return <p className="text-sm text-slate-600">{children}</p>;
}
