import { Suspense } from "react";

import { Loading } from "@/components/fetch-state";
import { IncidentDetailScreen } from "@/components/incident-detail";

export default function IncidentDetailPage() {
  return (
    // useSearchParams を使う部品を囲まないと、静的エクスポートのビルドが失敗する。
    <Suspense fallback={<Loading />}>
      <IncidentDetailScreen />
    </Suspense>
  );
}
