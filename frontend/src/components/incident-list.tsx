"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useRef, useState } from "react";

import { ApiError, listIncidents } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { detailHref, INCIDENT_STATUSES, listHref, parseStatus } from "@/lib/incident-url";
import { labelOf } from "@/lib/labels";
import type { IncidentPage, IncidentStatus, IncidentSummary } from "@/lib/types";
import { useResource } from "@/lib/use-resource";

import { Badge } from "./badge";
import { Button, FetchError, Loading, RefreshBar } from "./fetch-state";

export function IncidentListScreen() {
  const status = parseStatus(useSearchParams().get("status"));
  // 絞り込みを変えたら前の一覧を残さないように、key で作り直す。
  return <IncidentList key={status ?? "all"} status={status} />;
}

/** 2 ページ目以降。先頭のページを取得し直したら捨てる。 */
type Rest = { items: IncidentSummary[]; nextToken: string | null };

function useIncidentList(status?: IncidentStatus) {
  const load = useCallback(() => listIncidents({ status }), [status]);
  const { reload, ...first } = useResource(load);
  const [rest, setRest] = useState<{ of: IncidentPage; value: Rest } | null>(null);
  const [more, setMore] = useState<"idle" | "loading" | ApiError>("idle");
  const latestMore = useRef(0);

  const page = first.data;
  const current: Rest =
    page && rest?.of === page ? rest.value : { items: [], nextToken: page?.next_token ?? null };

  function refresh() {
    latestMore.current += 1;
    setMore("idle");
    reload();
  }

  async function loadMore() {
    if (page === null || current.nextToken === null) return;
    const ticket = ++latestMore.current;
    setMore("loading");
    try {
      const next = await listIncidents({ status, nextToken: current.nextToken });
      if (ticket !== latestMore.current) return;
      const items = [...current.items, ...next.items];
      setRest({ of: page, value: { items, nextToken: next.next_token } });
      setMore("idle");
    } catch (error) {
      if (ticket === latestMore.current) setMore(error as ApiError);
    }
  }

  return {
    ...first,
    items: page && [...page.items, ...current.items],
    hasMore: current.nextToken !== null,
    more,
    refresh,
    loadMore,
    // next_token が使えなくなったときは、続きを取得できないので先頭からやり直す。
    retryMore: more instanceof ApiError && more.code === "invalid_request" ? refresh : loadMore,
  };
}

function IncidentList({ status }: { status?: IncidentStatus }) {
  const list = useIncidentList(status);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Incident 一覧</h1>
        {list.fetchedAt && (
          <RefreshBar
            fetchedAt={list.fetchedAt}
            failed={list.failed !== null}
            loading={list.loading}
            onRefresh={list.refresh}
          />
        )}
      </div>
      <StatusFilter selected={status} />
      {list.items === null ? (
        list.loading ? (
          <Loading />
        ) : (
          <FetchError onRetry={list.refresh} />
        )
      ) : (
        <>
          {list.items.length > 0 && <IncidentTable items={list.items} status={status} />}
          {list.items.length === 0 && !list.hasMore && (
            <p className="py-8 text-center text-slate-600">該当する Incident はありません</p>
          )}
          {list.more instanceof ApiError ? (
            <FetchError onRetry={list.retryMore} />
          ) : (
            list.hasMore && (
              <div className="text-center">
                <Button
                  label="もっと見る"
                  onClick={list.loadMore}
                  disabled={list.more === "loading"}
                />
              </div>
            )
          )}
        </>
      )}
    </div>
  );
}

function StatusFilter({ selected }: { selected?: IncidentStatus }) {
  const router = useRouter();
  return (
    <div role="group" aria-label="状態で絞り込む" className="flex flex-wrap gap-2">
      {[undefined, ...INCIDENT_STATUSES].map((status) => (
        <button
          key={status ?? "all"}
          type="button"
          aria-pressed={status === selected}
          onClick={() => router.push(listHref(status))}
          className="rounded-full border border-slate-300 bg-white px-3 py-1 text-sm hover:bg-slate-100 aria-pressed:border-slate-900 aria-pressed:bg-slate-900 aria-pressed:text-white"
        >
          {status ? labelOf("status", status) : "すべて"}
        </button>
      ))}
    </div>
  );
}

const HEADERS = ["重大度", "状態", "Incident", "原因候補 (AI の推定)", "検知"];
const CELL = "md:px-3 md:py-3 md:align-top";

/** 幅が狭いときは、同じ表を CSS で 1 行 1 枚のカードにする。 */
function IncidentTable({ items, status }: { items: IncidentSummary[]; status?: IncidentStatus }) {
  return (
    <table className="w-full text-sm max-md:block md:rounded-lg md:border md:border-slate-200 md:bg-white">
      <thead className="text-left text-slate-600 max-md:sr-only">
        <tr className="md:border-b md:border-slate-200">
          {HEADERS.map((name) => (
            <th key={name} scope="col" className="px-3 py-2 font-medium whitespace-nowrap">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="max-md:block max-md:space-y-3 md:divide-y md:divide-slate-200">
        {items.map((item) => (
          <tr
            key={item.id}
            className="max-md:flex max-md:flex-wrap max-md:gap-2 max-md:rounded-lg max-md:border max-md:border-slate-200 max-md:bg-white max-md:p-4"
          >
            <td className={CELL}>
              <Badge kind="severity" value={item.severity} />
            </td>
            <td className={CELL}>
              <Badge kind="status" value={item.status} />
            </td>
            <td className={`${CELL} max-md:w-full`}>
              <Link
                href={detailHref(item.id, status)}
                className="block text-blue-800 hover:underline"
              >
                <span className="block text-xs text-slate-600">{item.display_id}</span>{" "}
                <span className="font-medium wrap-anywhere">{item.title}</span>
              </Link>
            </td>
            <td className={`${CELL} max-md:w-full`}>
              <CardLabel text="原因候補 (AI の推定)" />
              <CauseCell item={item} />
            </td>
            <td className={`${CELL} whitespace-nowrap text-slate-600 max-md:w-full`}>
              <CardLabel text="検知" />
              <div>{formatDateTime(item.detected_at)}</div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** カードでは列の見出しが見えないため、項目の名前を添える。 */
function CardLabel({ text }: { text: string }) {
  return <p className="text-xs text-slate-600 md:hidden">{text}</p>;
}

function CauseCell({ item }: { item: IncidentSummary }) {
  if (item.analysis_status !== "succeeded") {
    return <span>{labelOf("analysisStatus", item.analysis_status)}</span>;
  }
  // 候補があっても表示しない。原因が特定できたように見えるためである (D-21)。
  if (item.conclusion === "inconclusive") return <span>原因不明</span>;
  return (
    <div className="flex flex-wrap items-baseline gap-2">
      {item.top_cause_likelihood && <Badge kind="likelihood" value={item.top_cause_likelihood} />}
      <span className="wrap-anywhere">{item.top_cause ?? "—"}</span>
    </div>
  );
}
