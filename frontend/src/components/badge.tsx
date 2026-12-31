import { labelOf, type LabelKind } from "@/lib/labels";

const NEUTRAL = "bg-slate-100 text-slate-700 ring-slate-300";
const RED = "bg-red-50 text-red-800 ring-red-300";
const AMBER = "bg-amber-50 text-amber-900 ring-amber-300";
const BLUE = "bg-blue-50 text-blue-800 ring-blue-300";
const GREEN = "bg-green-50 text-green-800 ring-green-300";

const TONES: Partial<Record<LabelKind, Record<string, string>>> = {
  severity: { critical: RED, high: AMBER },
  status: { open: BLUE, mitigated: AMBER, resolved: GREEN },
  analysisStatus: { failed: RED },
  likelihood: { likely: BLUE },
  risk: { requires_approval: AMBER },
  verdict: { correct: GREEN, incorrect: RED },
};

/** 色だけで意味を伝えないように、必ず表示名を入れる。 */
export function Badge({ kind, value }: { kind: LabelKind; value: string }) {
  const tone = TONES[kind]?.[value] ?? NEUTRAL;
  return (
    <span
      className={`inline-block rounded px-2 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset ${tone}`}
    >
      {labelOf(kind, value)}
    </span>
  );
}
