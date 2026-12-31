import { Badge } from "@/components/badge";
import { formatDateTime } from "@/lib/format";
import { labelOf } from "@/lib/labels";
import type { Analysis, CauseCandidate, CauseVerdict, Incident } from "@/lib/types";

import { IdLinks, JUMP_TARGET, Muted, PANEL, Section } from "./parts";

export function Causes({ incident }: { incident: Incident }) {
  const { analysis, evidence, feedback } = incident;
  const isRuledOut = (cause: CauseCandidate) => cause.likelihood === "ruled_out";
  const remaining = analysis.cause_candidates.filter((cause) => !isRuledOut(cause));
  const ruledOut = analysis.cause_candidates.filter(isRuledOut);

  const card = (cause: CauseCandidate) => (
    <CauseCard
      key={cause.id}
      cause={cause}
      verdicts={feedback.cause_verdicts.filter((verdict) => verdict.cause_id === cause.id)}
    />
  );

  return (
    <Section title="原因候補">
      {feedback.confirmed_root_cause !== null && (
        <div className="rounded-lg border border-green-300 bg-green-50 p-4">
          <h3 className="text-sm font-medium text-green-800">人が確定した根本原因</h3>
          <p className="wrap-anywhere">{feedback.confirmed_root_cause}</p>
        </div>
      )}
      <AnalysisResult analysis={analysis} hasEvidence={evidence.length > 0} />
      {analysis.cause_candidates.length > 0 && (
        <Muted>AI による推定です。証拠を確認してください。</Muted>
      )}
      {remaining.map(card)}
      {ruledOut.length > 0 && (
        <>
          <h3 className="pt-2 font-medium">否定された候補</h3>
          {ruledOut.map(card)}
        </>
      )}
      {analysis.open_questions.length > 0 && (
        <div className={PANEL}>
          <h3 className="font-medium">確認できなかった点</h3>
          <ul className="list-disc pl-5 text-sm wrap-anywhere">
            {analysis.open_questions.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  );
}

function AnalysisResult({ analysis, hasEvidence }: { analysis: Analysis; hasEvidence: boolean }) {
  switch (analysis.status) {
    case "pending":
      return <p>分析待ちです</p>;
    case "running":
      return <p>分析中です</p>;
    case "failed":
      return (
        <div className="rounded-lg border border-red-300 bg-red-50 p-4">
          <p className="font-medium text-red-800">分析に失敗しました</p>
          <p className="text-sm wrap-anywhere">{analysis.error}</p>
          {hasEvidence && <p className="text-sm">収集済みの証拠を確認してください</p>}
        </div>
      );
    case "succeeded":
      return (
        <div>
          {analysis.conclusion === "inconclusive" && (
            <p className="font-semibold">AI の結論: 原因不明</p>
          )}
          <p className="wrap-anywhere">{analysis.summary}</p>
        </div>
      );
    default:
      // API が後から増やした状態。
      return <p>{labelOf("analysisStatus", analysis.status)}</p>;
  }
}

function CauseCard({ cause, verdicts }: { cause: CauseCandidate; verdicts: CauseVerdict[] }) {
  return (
    <div id={cause.id} tabIndex={-1} className={`${PANEL} ${JUMP_TARGET} space-y-2`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-slate-600">{cause.id}</span>
        <Badge kind="likelihood" value={cause.likelihood} />
        <h4 className="font-medium wrap-anywhere">{cause.title}</h4>
      </div>
      <p className="text-sm wrap-anywhere">{cause.description}</p>
      <p className="flex flex-wrap items-center gap-2 text-sm">
        根拠: <IdLinks ids={cause.evidence_ids} />
      </p>
      {verdicts.map((verdict) => (
        <div key={verdict.judged_at} className="border-t border-slate-200 pt-2 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span>人の判定</span>
            <Badge kind="verdict" value={verdict.verdict} />
            <span className="text-slate-600">{formatDateTime(verdict.judged_at)}</span>
          </div>
          {verdict.comment !== null && <p className="wrap-anywhere">{verdict.comment}</p>}
        </div>
      ))}
    </div>
  );
}
