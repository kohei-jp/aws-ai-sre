import { Suspense } from "react";

import { Loading } from "@/components/fetch-state";
import { IncidentListScreen } from "@/components/incident-list";

export default function IncidentListPage() {
  return (
    <>
      <title>Incident 一覧 | AWS AI SRE</title>
      {/* useSearchParams を使う部品を囲まないと、静的エクスポートのビルドが失敗する。 */}
      <Suspense fallback={<Loading />}>
        <IncidentListScreen />
      </Suspense>
    </>
  );
}
