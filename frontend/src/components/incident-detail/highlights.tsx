import type { ReactNode } from "react";

import { Badge } from "@/components/badge";
import type { LabelKind } from "@/lib/labels";
import type { Incident } from "@/lib/types";

import { alarmFields, Fields, JumpLink, PANEL } from "./parts";

/** 画面を開いてすぐに、結論と次の行動が分かるようにする (D-27)。 */
export function Highlights({ incident }: { incident: Incident }) {
  const items =
    incident.analysis.status === "succeeded" ? conclusionItems(incident) : alarmItems(incident);
  return (
    <section aria-label="要点" className={PANEL}>
      <Fields items={items} />
    </section>
  );
}

function conclusionItems({ analysis, feedback, status }: Incident): Record<string, ReactNode> {
  const cause = analysis.cause_candidates.find(({ likelihood }) => likelihood !== "ruled_out");
  const action = analysis.recommended_actions[0];
  const items: Record<string, ReactNode> = {};

  if (feedback.confirmed_root_cause !== null) {
    items["人が確定した根本原因"] = feedback.confirmed_root_cause;
  } else if (analysis.conclusion === "inconclusive") {
    // 候補があっても表示しない。原因が特定できたように見えるためである (D-21)。
    items["原因候補 (AI の推定)"] = "原因不明";
  } else {
    items["原因候補 (AI の推定)"] = cause && (
      <Highlight kind="likelihood" value={cause.likelihood} target={cause} />
    );
  }
  if (action && status !== "resolved") {
    items["最初にやること"] = <Highlight kind="risk" value={action.risk} target={action} />;
  }
  return items;
}

/** 分析の結果がないときに、担当者が自分で調査を始めるための手がかり。 */
function alarmItems({ trigger }: Incident): Record<string, ReactNode> {
  return Object.fromEntries(
    Object.entries(alarmFields(trigger)).filter(([, value]) => value !== null),
  );
}

function Highlight(props: {
  kind: LabelKind;
  value: string;
  target: { id: string; title: string };
}) {
  return (
    <span className="flex flex-wrap items-center gap-2">
      <Badge kind={props.kind} value={props.value} />
      <JumpLink id={props.target.id} className="font-medium text-blue-800 hover:underline">
        {props.target.title}
      </JumpLink>
    </span>
  );
}
