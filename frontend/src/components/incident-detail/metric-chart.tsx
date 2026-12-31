import { formatCount, formatDateTime } from "@/lib/format";
import type { MetricEvidence } from "@/lib/types";

const WIDTH = 600;
const HEIGHT = 160;

/**
 * 折れ線グラフ。ライブラリは使わない (D-17)。
 *
 * 線は画面の幅に合わせて引き伸ばす。文字まで伸び縮みしないように、文字は SVG の外に置く。
 */
export function MetricChart(props: { evidence: MetricEvidence; alarmAt: string }) {
  const { title, datapoints } = props.evidence;
  const first = datapoints[0];
  const last = datapoints.at(-1);
  if (first === undefined || last === undefined) return <p>データがありません</p>;

  const start = Date.parse(first.timestamp);
  const end = Date.parse(last.timestamp);
  const values = datapoints.map((point) => point.value);
  // 縦軸には必ず 0 を含める。
  const bottom = Math.min(0, ...values);
  const top = Math.max(0, ...values) || 1;

  // 1 点だけのときは、横幅が 0 になるので中央に置く。
  const x = (time: number) =>
    end === start ? WIDTH / 2 : ((time - start) / (end - start)) * WIDTH;
  const y = (value: number) => HEIGHT - ((value - bottom) / (top - bottom)) * HEIGHT;

  const alarm = Date.parse(props.alarmAt);
  const showsAlarm = start <= alarm && alarm <= end;
  const points = datapoints.map((p) => `${x(Date.parse(p.timestamp))},${y(p.value)}`);
  // 点が 1 つだと線にならないため、短い横線にして見えるようにする。
  if (points.length === 1) points.push(`${WIDTH / 2 + 4},${y(first.value)}`);

  return (
    <figure className="space-y-1 text-xs text-slate-600">
      <div className="flex gap-2">
        <div className="flex h-40 flex-col justify-between text-right tabular-nums">
          <span>{formatCount(top)}</span>
          <span>{formatCount(bottom)}</span>
        </div>
        <div className="min-w-0 flex-1 space-y-1">
          <svg
            role="img"
            aria-label={`${title} のグラフ`}
            viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            preserveAspectRatio="none"
            className="h-40 w-full overflow-visible border-y border-slate-200"
          >
            {bottom < 0 && (
              <line x1={0} x2={WIDTH} y1={y(0)} y2={y(0)} className="stroke-slate-300" />
            )}
            {showsAlarm && (
              <line
                data-testid="alarm-line"
                x1={x(alarm)}
                x2={x(alarm)}
                y1={0}
                y2={HEIGHT}
                strokeWidth={2}
                strokeDasharray="4 3"
                vectorEffect="non-scaling-stroke"
                className="stroke-red-700"
              />
            )}
            <polyline
              points={points.join(" ")}
              fill="none"
              strokeWidth={2}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              className="stroke-blue-700"
            />
          </svg>
          <div className="flex flex-wrap justify-between gap-x-4">
            <span>{formatDateTime(first.timestamp)}</span>
            <span>{formatDateTime(last.timestamp)}</span>
          </div>
        </div>
      </div>
      {showsAlarm && (
        <p className="text-red-800">アラームの発火 (破線): {formatDateTime(props.alarmAt)}</p>
      )}
    </figure>
  );
}
