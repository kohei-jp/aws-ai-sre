import { formatDateTime } from "@/lib/format";

const BUTTON =
  "rounded border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50";

export function Button(props: { label: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button type="button" className={BUTTON} onClick={props.onClick} disabled={props.disabled}>
      {props.label}
    </button>
  );
}

export function Loading() {
  return (
    <p role="status" className="py-8 text-center text-slate-600">
      読み込み中
    </p>
  );
}

function FetchErrorText() {
  return (
    <p role="alert" className="text-sm text-red-800">
      データを取得できませんでした
    </p>
  );
}

export function FetchError({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 py-8">
      <FetchErrorText />
      <Button label="再試行" onClick={onRetry} />
    </div>
  );
}

/** 表示中のデータの取得時刻と「更新」。古い情報だと気付けるように並べて置く。 */
export function RefreshBar(props: {
  fetchedAt: string;
  failed: boolean;
  loading: boolean;
  onRefresh: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {props.failed && <FetchErrorText />}
      <p className="text-sm text-slate-600">取得: {formatDateTime(props.fetchedAt)}</p>
      <Button
        label={props.loading ? "更新中" : "更新"}
        onClick={props.onRefresh}
        disabled={props.loading}
      />
    </div>
  );
}
