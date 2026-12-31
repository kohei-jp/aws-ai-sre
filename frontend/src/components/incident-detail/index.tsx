"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback } from "react";

import { Badge } from "@/components/badge";
import { FetchError, Loading, RefreshBar } from "@/components/fetch-state";
import { getIncident } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { isUlid, listHref, parseStatus } from "@/lib/incident-url";
import type { Incident } from "@/lib/types";
import { useResource } from "@/lib/use-resource";

import { Causes } from "./causes";
import { EvidenceSection } from "./evidence";
import { Fields } from "./parts";
import { ActionsSection, ImpactSection, InvestigationSection, TimelineSection } from "./sections";

export function IncidentDetailScreen() {
  const query = useSearchParams();
  const id = query.get("id");
  const backHref = listHref(parseStatus(query.get("status")));
  // 別の Incident に移ったときに前の内容を残さないように、key で作り直す。
  return id !== null && isUlid(id) ? (
    <IncidentDetail key={id} id={id} backHref={backHref} />
  ) : (
    <>
      <BackLink href={backHref} />
      <NotFound />
    </>
  );
}

function IncidentDetail({ id, backHref }: { id: string; backHref: string }) {
  const load = useCallback(() => getIncident(id), [id]);
  const { data: incident, failed, loading, fetchedAt, reload } = useResource(load);
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackLink href={backHref} />
        {fetchedAt && (
          <RefreshBar fetchedAt={fetchedAt} failed={failed !== null} onRefresh={reload} />
        )}
      </div>
      {incident ? (
        <>
          <Header incident={incident} />
          <ImpactSection incident={incident} />
          <Causes incident={incident} />
          <ActionsSection incident={incident} />
          <EvidenceSection incident={incident} />
          <TimelineSection incident={incident} />
          <InvestigationSection incident={incident} />
        </>
      ) : loading ? (
        <Loading />
      ) : failed?.code === "incident_not_found" ? (
        <NotFound />
      ) : (
        <FetchError onRetry={reload} />
      )}
    </div>
  );
}

function BackLink({ href }: { href: string }) {
  return (
    <Link href={href} className="text-sm text-blue-800 hover:underline">
      ← 一覧へ戻る
    </Link>
  );
}

function NotFound() {
  return <p className="py-8 text-center">Incident が見つかりません</p>;
}

function Header({ incident }: { incident: Incident }) {
  return (
    <header className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Badge kind="severity" value={incident.severity} />
        <Badge kind="status" value={incident.status} />
        <Badge kind="analysisStatus" value={incident.analysis.status} />
        <span className="text-sm text-slate-600">{incident.display_id}</span>
      </div>
      <h1 className="text-xl font-semibold wrap-anywhere">{incident.title}</h1>
      <Fields
        items={{
          検知: formatDateTime(incident.detected_at),
          ...(incident.resolved_at !== null && { 解決: formatDateTime(incident.resolved_at) }),
        }}
      />
    </header>
  );
}
