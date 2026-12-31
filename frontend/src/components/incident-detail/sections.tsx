import { Badge } from "@/components/badge";
import { formatCount, formatDateTime, formatPercent } from "@/lib/format";
import { labelOf } from "@/lib/labels";
import type { Incident } from "@/lib/types";

import { Fields, IdLinks, Muted, PANEL, Section } from "./parts";

export function ImpactSection({ incident }: { incident: Incident }) {
  const { impact, trigger } = incident;
  return (
    <Section title="影響">
      <div className={`${PANEL} space-y-3`}>
        <p className="wrap-anywhere">{impact.summary}</p>
        <Fields
          items={{
            最大エラー率: formatPercent(impact.peak_error_rate_percent),
            "失敗したリクエスト数 (推定)": formatCount(impact.estimated_failed_requests),
            影響の開始: formatDateTime(impact.started_at),
            影響の終了: impact.ended_at === null ? "未確定" : formatDateTime(impact.ended_at),
            アラームの復旧:
              trigger.recovered_at === null ? "未復旧" : formatDateTime(trigger.recovered_at),
          }}
        />
        <div className="text-sm">
          <h3 className="text-slate-600">影響を受けたリソース</h3>
          <ul className="space-y-1">
            {impact.affected_resources.map((resource) => (
              <li key={resource.resource_id} className="flex flex-wrap gap-x-3 wrap-anywhere">
                <span className="font-medium">{resource.name}</span>
                <span className="text-slate-600">{resource.resource_type}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  );
}

export function ActionsSection({ incident }: { incident: Incident }) {
  const actions = incident.analysis.recommended_actions;
  if (incident.analysis.status !== "succeeded") return null;
  return (
    <Section title="推奨対応">
      {actions.length === 0 ? (
        <Muted>推奨対応はありません</Muted>
      ) : (
        <Muted>提案です。システムは実行しません。</Muted>
      )}
      <ol className="space-y-3">
        {actions.map((action) => (
          <li key={action.id} className={`${PANEL} space-y-2`}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-slate-600">{action.id}</span>
              <Badge kind="risk" value={action.risk} />
              <h3 className="font-medium wrap-anywhere">{action.title}</h3>
            </div>
            <p className="text-sm wrap-anywhere">{action.description}</p>
            {action.related_cause_ids.length > 0 && (
              <p className="flex flex-wrap items-center gap-2 text-sm">
                関連: <IdLinks ids={action.related_cause_ids} />
              </p>
            )}
          </li>
        ))}
      </ol>
    </Section>
  );
}

export function TimelineSection({ incident }: { incident: Incident }) {
  const events = incident.timeline.toSorted((a, b) => Date.parse(a.at) - Date.parse(b.at));
  return (
    <Section title="タイムライン">
      {events.length === 0 && <Muted>記録はありません</Muted>}
      <ol className="space-y-3 border-l-2 border-slate-300 pl-4 text-sm">
        {events.map((event, index) => (
          <li key={index}>
            <div className="flex flex-wrap items-center gap-x-3 text-slate-600">
              <span>{formatDateTime(event.at)}</span>
              <span>{labelOf("actor", event.actor)}</span>
              <IdLinks ids={event.evidence_ids} />
            </div>
            <p className="wrap-anywhere">{event.summary}</p>
          </li>
        ))}
      </ol>
    </Section>
  );
}

export function InvestigationSection({ incident }: { incident: Incident }) {
  const { trigger, analysis, investigation_window: window } = incident;
  const metric = [trigger.namespace, trigger.metric_name].filter((name) => name !== null);
  const end = window.end === null ? "未確定" : formatDateTime(window.end);
  return (
    <Section title="調査の情報">
      <div className={PANEL}>
        <Fields
          items={{
            アラーム名: trigger.alarm_name,
            アラームの種類: labelOf("alarmType", trigger.alarm_type),
            メトリクス: metric.join(" ") || null,
            式: trigger.expression,
            しきい値: formatCount(trigger.threshold),
            比較方法: trigger.comparison,
            発火の理由: trigger.reason,
            調査した時間の範囲: `${formatDateTime(window.start)} 〜 ${end}`,
            分析の方法: analysis.analyzer,
            "モデル ID": analysis.model_id,
            分析の開始: formatDateTime(analysis.started_at),
            分析の終了: formatDateTime(analysis.finished_at),
            "アカウント ID": incident.account_id,
            リージョン: incident.region,
            更新時刻: formatDateTime(incident.updated_at),
          }}
        />
      </div>
    </Section>
  );
}
