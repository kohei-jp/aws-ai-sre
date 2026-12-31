"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

// 静的エクスポートではサーバーで転送できないため、ブラウザで移動する。
export default function HomePage() {
  const router = useRouter();
  useEffect(() => router.replace("/incidents"), [router]);
  return <Link href="/incidents">Incident 一覧へ</Link>;
}
