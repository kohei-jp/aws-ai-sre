import { formatCount, formatDateTime } from "@/lib/format";
import type { Evidence, Incident, MetricEvidence } from "@/lib/types";

import { MetricChart } from "./metric-chart";
import { Fields, Muted, PANEL, Section } from "./parts";

// 折り返さず、カードの中だけを横にスクロールさせる。
const CODE = "max-w-full overflow-x-auto rounded bg-slate-100 p-3 font-mono text-xs";

export function EvidenceSection({ incident }: { incident: Incident }) {
  return (
    <Section title="証拠">
      {incident.evidence.length === 0 && <Muted>証拠はまだありません</Muted>}
      {incident.evidence.map((evidence) => (
        <EvidenceCard
          key={evidence.id}
          evidence={evidence}
          alarmAt={incident.trigger.state_changed_at}
        />
      ))}
    </Section>
  );
}

function EvidenceCard({ evidence, alarmAt }: { evidence: Evidence; alarmAt: string }) {
  const { console_url: consoleUrl } = evidence;
  return (
    <article
      id={evidence.id}
      className={`${PANEL} scroll-mt-4 space-y-3 target:ring-2 target:ring-blue-700`}
    >
      <div>
        <div className="flex flex-wrap items-baseline gap-2">
          <span className="font-mono text-xs text-slate-600">{evidence.id}</span>
          <h3 className="font-medium wrap-anywhere">{evidence.title}</h3>
        </div>
        <p className="text-sm wrap-anywhere">{evidence.summary}</p>
      </div>
      <EvidenceBody evidence={evidence} alarmAt={alarmAt} />
      <Fields items={{ 取得元: evidence.source, 観測: formatDateTime(evidence.observed_at) }} />
      {/* javascript: などの危険な URL をリンクにしない。 */}
      {consoleUrl?.startsWith("https://") && (
        <a
          href={consoleUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-block text-sm text-blue-800 underline"
        >
          AWS コンソールで開く
        </a>
      )}
    </article>
  );
}

function EvidenceBody({ evidence, alarmAt }: { evidence: Evidence; alarmAt: string }) {
  switch (evidence.type) {
    case "metric":
      return (
        <>
          <MetricChart evidence={evidence} alarmAt={alarmAt} />
          {evidence.datapoints.length > 0 && <DatapointTable evidence={evidence} />}
          <Fields
            items={{
              メトリクス: `${evidence.namespace} ${evidence.metric_name}`,
              ディメンション: Object.entries(evidence.dimensions)
                .map(([name, value]) => `${name}: ${value}`)
                .join(", "),
              統計: evidence.stat,
              単位: evidence.unit,
            }}
          />
        </>
      );
    case "log":
      return (
        <>
          <pre className={CODE}>
            {evidence.lines
              .map((line) => `${formatDateTime(line.timestamp)}  ${line.message}`)
              .join("\n")}
          </pre>
          <Fields items={{ ロググループ: evidence.log_group, クエリ: evidence.query }} />
        </>
      );
    case "cloudtrail_event":
      return (
        <Fields
          items={{
            イベント名: evidence.event_name,
            サービス: evidence.event_source,
            "イベント ID": evidence.event_id,
            実行者: evidence.user_identity,
            対象リソース: evidence.resources.join(", ") || null,
            リクエストの内容: evidence.request_parameters && (
              <pre className={CODE}>{JSON.stringify(evidence.request_parameters, null, 2)}</pre>
            ),
          }}
        />
      );
    case "resource_state":
      return (
        <>
          <Fields
            items={{ リソース: evidence.resource.name, 種類: evidence.resource.resource_type }}
          />
          <table className="text-sm">
            <tbody>
              {Object.entries(evidence.state).map(([name, value]) => (
                <tr key={name} className="border-y border-slate-200">
                  <th scope="row" className="py-1 pr-6 text-left font-normal text-slate-600">
                    {name}
                  </th>
                  <td className="py-1 wrap-anywhere">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      );
    default:
      // API が後から増やした種類。共通の項目だけを表示する。
      return null;
  }
}

function DatapointTable({ evidence }: { evidence: MetricEvidence }) {
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-blue-800">データの表</summary>
      <table className="mt-2">
        <thead className="text-left text-slate-600">
          <tr>
            <th scope="col" className="pr-6 font-normal">
              時刻
            </th>
            <th scope="col" className="text-right font-normal">
              値
            </th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {evidence.datapoints.map((point) => (
            <tr key={point.timestamp}>
              <td className="pr-6">{formatDateTime(point.timestamp)}</td>
              <td className="text-right">{formatCount(point.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
