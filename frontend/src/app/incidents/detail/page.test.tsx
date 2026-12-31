import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Incident } from "@/lib/types";
import { stubFetch } from "@/test/fetch";
import { makeIncident, makeUnanalyzedIncident } from "@/test/fixtures";
import { navigate } from "@/test/navigation";

import IncidentDetailPage from "./page";

vi.mock("next/navigation", () => import("@/test/navigation"));

const ID = "01JF3Q8Z5N6V7W8X9Y0ZABCDEF";
let requests: ReturnType<typeof stubFetch>;

function open(query = `?id=${ID}`) {
  navigate(`/incidents/detail${query}`);
  render(<IncidentDetailPage />);
}

function request(index: number) {
  const found = requests[index];
  expect(found, `${index + 1} 回目の取得`).toBeDefined();
  return found!;
}

async function show(incident: Incident) {
  open();
  await request(0).respond(incident);
}

const section = (name: string) => within(screen.getByRole("region", { name }));
const card = (id: string) => within(document.getElementById(id)!);
const click = (name: string) => userEvent.click(screen.getByRole("button", { name }));

/** 項目名と値の組から、値の文字列を返す。 */
function field(area: ReturnType<typeof within>, name: string) {
  return area.getByText(name, { selector: "dt" }).nextElementSibling?.textContent;
}

function withAnalysis(changes: Partial<Incident["analysis"]>): Incident {
  const incident = makeIncident();
  return { ...incident, analysis: { ...incident.analysis, ...changes } };
}

function withEvidence(evidence: object): Incident {
  const incident = withAnalysis({ cause_candidates: [], conclusion: "inconclusive" });
  return { ...incident, timeline: [], evidence: [evidence as Incident["evidence"][number]] };
}

const [METRIC, , LOG] = makeIncident().evidence;

beforeEach(() => {
  requests = stubFetch();
});

afterEach(() => {
  window.location.hash = "";
});

// docs/05-ui/incident-detail.md
describe("画面の全体", () => {
  it("設計書の順に節を並べる", async () => {
    await show(makeIncident());
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "影響",
      "原因候補",
      "推奨対応",
      "証拠",
      "タイムライン",
      "調査の情報",
    ]);
  });

  it("要点を、影響より前に置く", async () => {
    await show(makeIncident());
    const names = screen.getAllByRole("region").map((region) => region.getAttribute("aria-label"));
    expect(names.slice(0, 2)).toEqual(["要点", "影響"]);
  });

  it("タブ名に番号とタイトルを入れる", async () => {
    open();
    expect(document.title).toBe("Incident 詳細 | AWS AI SRE");
    await request(0).respond(makeIncident());
    expect(document.title).toBe("INC-20261213-CDEF ALB 5xx 増加 (shop-prod-alb) | AWS AI SRE");
  });

  it("Incident が見つからないときも、画面の名前をタブ名にする", () => {
    document.title = "別の画面";
    open("");
    expect(document.title).toBe("Incident 詳細 | AWS AI SRE");
  });

  it("見出しに状態、番号、タイトル、検知時刻を表示する", async () => {
    await show(makeIncident());
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "ALB 5xx 増加 (shop-prod-alb)",
    );
    const header = within(screen.getByRole("heading", { level: 1 }).closest("header")!);
    for (const text of ["緊急", "対応中", "分析完了", "INC-20261213-CDEF"]) {
      expect(header.getByText(text)).toBeVisible();
    }
    expect(field(header, "検知")).toBe("2026-12-13 10:08:00 JST");
    expect(header.queryByText("解決")).not.toBeInTheDocument();
  });

  it("解決した時刻は、値があるときに表示する", async () => {
    await show(makeIncident({ resolved_at: "2026-12-13T03:00:00Z" }));
    const header = within(screen.getByRole("heading", { level: 1 }).closest("header")!);
    expect(field(header, "解決")).toBe("2026-12-13 12:00:00 JST");
  });

  it.each(["", "?id=", "?id=INC-20261213-CDEF", "?id=01JF3Q8Z5N6V7W8X9Y0ZABCDEU"])(
    "URL が「%s」なら API を呼ばず、見つからないと表示する",
    (query) => {
      open(query);
      expect(screen.getByText("Incident が見つかりません")).toBeVisible();
      expect(requests).toHaveLength(0);
    },
  );

  it("incident_not_found なら、見つからないと表示し、一覧へリンクする", async () => {
    open();
    expect(request(0).url.pathname).toBe(`/api/v1/incidents/${ID}`);
    await request(0).respondError("incident_not_found", 404);
    expect(screen.getByText("Incident が見つかりません")).toBeVisible();
    expect(screen.getByRole("link", { name: /一覧へ戻る/ })).toHaveAttribute("href", "/incidents");
    expect(screen.queryByRole("button", { name: "再試行" })).not.toBeInTheDocument();
  });

  it.each([
    ["", "/incidents"],
    ["&status=open", "/incidents?status=open"],
    ["&status=unknown", "/incidents"],
  ])("URL の「%s」を引き継いで一覧へ戻る", async (query, href) => {
    open(`?id=${ID}${query}`);
    await request(0).respond(makeIncident());
    expect(screen.getByRole("link", { name: /一覧へ戻る/ })).toHaveAttribute("href", href);
  });
});

// docs/05-ui.md「データの取得」「読み込み中とエラー」
describe("取得の状態", () => {
  it("読み込み中のあと、失敗したら再試行できる", async () => {
    open();
    expect(screen.getByText("読み込み中")).toBeVisible();
    await request(0).respondError("internal_error", 500);
    expect(screen.getByText("データを取得できませんでした")).toBeVisible();
    expect(screen.queryByText(/raw message/)).not.toBeInTheDocument();
    await click("再試行");
    await request(1).respond(makeIncident());
    expect(screen.getByRole("heading", { level: 1 })).toBeVisible();
  });

  it("「更新」に失敗しても、表示中の内容を残す", async () => {
    await show(makeIncident());
    await click("更新");
    await request(1).disconnect();
    expect(screen.getByText("データを取得できませんでした")).toBeVisible();
    expect(screen.getByRole("region", { name: "影響" })).toBeVisible();
  });

  it("「更新」の取得中は「更新中」と表示し、押せないようにする", async () => {
    await show(makeIncident());
    await click("更新");
    expect(screen.getByRole("button", { name: "更新中" })).toBeDisabled();
    await request(1).disconnect();
    expect(screen.getByRole("button", { name: "更新" })).toBeEnabled();
  });

  it("「更新」で内容が新しくなる", async () => {
    await show(makeIncident());
    await click("更新");
    await request(1).respond(makeIncident({ title: "新しいタイトル" }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("新しいタイトル");
  });

  it("操作のボタンは「更新」だけにする", async () => {
    await show(makeIncident());
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["更新"]);
  });
});

// docs/05-ui/incident-detail.md「要点」
describe("要点", () => {
  const CAUSE = "原因候補 (AI の推定)";
  const ACTION = "最初にやること";

  it("先頭の原因候補と推奨対応を表示し、それぞれへリンクする", async () => {
    await show(makeIncident());
    const highlights = section("要点");
    expect(field(highlights, CAUSE)).toContain("有力");
    expect(field(highlights, ACTION)).toContain("確認のみ");
    for (const [name, id] of [
      ["環境変数の設定漏れ", "C-1"],
      ["差分を確認する", "A-1"],
    ] as const) {
      expect(highlights.getByRole("link", { name })).toHaveAttribute("href", `#${id}`);
      expect(card(id).getByText(name)).toBeVisible();
    }
    expect(highlights.queryByText("アラーム名")).not.toBeInTheDocument();
  });

  it("否定された候補は、先頭にあっても表示しない", async () => {
    const [likely, , ruledOut] = makeIncident().analysis.cause_candidates;
    await show(withAnalysis({ cause_candidates: [ruledOut!, likely!] }));
    expect(field(section("要点"), CAUSE)).toContain("環境変数の設定漏れ");
  });

  it("否定されていない候補がなければ — と表示する", async () => {
    await show(withAnalysis({ cause_candidates: [makeIncident().analysis.cause_candidates[2]!] }));
    expect(field(section("要点"), CAUSE)).toBe("—");
  });

  it("inconclusive なら、候補の名前を出さずに「原因不明」と表示する", async () => {
    await show(withAnalysis({ conclusion: "inconclusive" }));
    expect(field(section("要点"), CAUSE)).toBe("原因不明");
  });

  it("人が確定した根本原因があれば、原因候補の代わりに表示する", async () => {
    await show(
      makeIncident({ feedback: { cause_verdicts: [], confirmed_root_cause: "環境変数の削除" } }),
    );
    expect(field(section("要点"), "人が確定した根本原因")).toBe("環境変数の削除");
    expect(section("要点").queryByText(CAUSE)).not.toBeInTheDocument();
  });

  it.each<[string, Incident]>([
    ["推奨対応が 0 件", withAnalysis({ recommended_actions: [] })],
    ["解決済み", makeIncident({ status: "resolved" })],
  ])("%sなら「最初にやること」を表示しない", async (_name, incident) => {
    await show(incident);
    expect(section("要点").getByText(CAUSE)).toBeVisible();
    expect(section("要点").queryByText(ACTION)).not.toBeInTheDocument();
  });

  it.each(["pending", "running", "failed"] as const)(
    "分析が %s なら、アラームの情報を表示する",
    async (status) => {
      await show(makeUnanalyzedIncident(status));
      const highlights = section("要点");
      expect(field(highlights, "アラーム名")).toBe("shop-prod-alb-5xx");
      expect(field(highlights, "メトリクス")).toBe("AWS/ApplicationELB HTTPCode_Target_5XX_Count");
      expect(field(highlights, "しきい値")).toBe("50");
      expect(field(highlights, "比較方法")).toBe("GreaterThanThreshold");
      expect(field(highlights, "発火の理由 (文中の時刻は UTC)")).toBe("Threshold Crossed");
      for (const text of ["式", CAUSE, ACTION]) {
        expect(highlights.queryByText(text)).not.toBeInTheDocument();
      }
    },
  );
});

describe("影響", () => {
  it("要約、数値、時刻、リソースを表示する", async () => {
    await show(makeIncident());
    const impact = section("影響");
    expect(impact.getByText("購入 API の一部が失敗した")).toBeVisible();
    expect(field(impact, "最大エラー率")).toBe("18.4%");
    expect(field(impact, "失敗したリクエスト数 (推定)")).toBe("3,120");
    expect(field(impact, "影響の開始")).toBe("2026-12-13 10:05:00 JST");
    expect(field(impact, "影響の終了")).toBe("2026-12-13 10:29:00 JST");
    expect(field(impact, "アラームの復旧")).toBe("2026-12-13 10:30:00 JST");
    expect(impact.getByText("shop-prod-alb")).toBeVisible();
    expect(impact.getByText("AWS::ElasticLoadBalancingV2::LoadBalancer")).toBeVisible();
  });

  it("終了と復旧の時刻が null なら、未確定、未復旧と表示する", async () => {
    const base = makeIncident();
    await show({
      ...base,
      impact: { ...base.impact, ended_at: null, peak_error_rate_percent: null },
      trigger: { ...base.trigger, recovered_at: null },
    });
    expect(field(section("影響"), "影響の終了")).toBe("未確定");
    expect(field(section("影響"), "アラームの復旧")).toBe("未復旧");
    expect(field(section("影響"), "最大エラー率")).toBe("—");
  });
});

describe("原因候補", () => {
  const NOTE = "AI による推定です。証拠を確認してください。";

  it.each([
    ["pending", "分析待ちです"],
    ["running", "分析中です"],
    ["failed", "分析に失敗しました"],
  ] as const)("分析が %s なら「%s」と表示する", async (status, text) => {
    await show(makeUnanalyzedIncident(status));
    expect(section("原因候補").getByText(text)).toBeVisible();
    expect(section("原因候補").queryByText(NOTE)).not.toBeInTheDocument();
  });

  it("失敗なら理由を表示し、証拠の確認を促す。証拠は表示したままにする", async () => {
    await show(makeUnanalyzedIncident("failed"));
    expect(section("原因候補").getByText("AI の応答がなかった")).toBeVisible();
    expect(section("原因候補").getByText("収集済みの証拠を確認してください")).toBeVisible();
    expect(section("証拠").getByText("5xx の急増")).toBeVisible();
  });

  it("失敗で証拠が 0 件なら、証拠の確認を促さない", async () => {
    await show(makeUnanalyzedIncident("failed", { evidence: [], timeline: [] }));
    expect(section("原因候補").getByText("分析に失敗しました")).toBeVisible();
    expect(screen.queryByText("収集済みの証拠を確認してください")).not.toBeInTheDocument();
  });

  it("identified なら、要約、注記、原因候補を表示する", async () => {
    await show(makeIncident());
    const causes = section("原因候補");
    expect(causes.getByText("デプロイが原因の可能性が高い")).toBeVisible();
    expect(causes.getByText(NOTE)).toBeVisible();
    expect(causes.queryByText(/原因不明/)).not.toBeInTheDocument();
    const first = card("C-1");
    for (const text of ["環境変数の設定漏れ", "新しいタスクで例外が出ている", "有力"]) {
      expect(first.getByText(text)).toBeVisible();
    }
  });

  it("inconclusive なら、AI の結論が原因不明だと示し、要約と原因候補を表示する", async () => {
    await show(withAnalysis({ conclusion: "inconclusive" }));
    const causes = section("原因候補");
    expect(causes.getByText("AI の結論: 原因不明")).toBeVisible();
    expect(causes.getByText("デプロイが原因の可能性が高い")).toBeVisible();
    expect(causes.getByText("環境変数の設定漏れ")).toBeVisible();
  });

  it("候補が 0 件なら、注記を表示しない", async () => {
    await show(withAnalysis({ conclusion: "inconclusive", cause_candidates: [] }));
    expect(section("原因候補").getByText("AI の結論: 原因不明")).toBeVisible();
    expect(section("原因候補").queryByText(NOTE)).not.toBeInTheDocument();
  });

  it("すべての候補に証拠 ID を表示し、リンク先の証拠が画面内にある", async () => {
    const incident = makeIncident();
    await show(incident);
    for (const cause of incident.analysis.cause_candidates) {
      const links = card(cause.id).getAllByRole("link", { name: /^EV-/ });
      expect(links.map((link) => link.textContent)).toEqual(cause.evidence_ids);
      for (const link of links) {
        const target = document.querySelector(link.getAttribute("href")!);
        expect(screen.getByRole("region", { name: "証拠" })).toContainElement(
          target as HTMLElement,
        );
      }
    }
  });

  it("否定された候補を末尾にまとめる", async () => {
    await show(makeIncident());
    const heading = section("原因候補").getByRole("heading", { name: "否定された候補" });
    const follows = (id: string) =>
      Boolean(
        heading.compareDocumentPosition(document.getElementById(id)!) &
        Node.DOCUMENT_POSITION_FOLLOWING,
      );
    expect([follows("C-1"), follows("C-2"), follows("C-3")]).toEqual([false, false, true]);
  });

  it("否定された候補がなければ、その見出しを表示しない", async () => {
    const causes = makeIncident().analysis.cause_candidates.slice(0, 2);
    await show(withAnalysis({ cause_candidates: causes }));
    expect(section("原因候補").getByText("決済 API の障害")).toBeVisible();
    expect(screen.queryByText("否定された候補")).not.toBeInTheDocument();
  });

  it("確認できなかった点と人の判定を、値があるときに表示する", async () => {
    await show(
      makeIncident({
        feedback: {
          cause_verdicts: [
            {
              cause_id: "C-1",
              verdict: "correct",
              comment: "差分で確認した",
              judged_at: "2026-12-13T03:00:00Z",
            },
          ],
          confirmed_root_cause: "環境変数の削除",
        },
      }),
    );
    const causes = section("原因候補");
    expect(causes.getByText("確認できなかった点")).toBeVisible();
    expect(causes.getByText("設定が外れた経緯")).toBeVisible();
    expect(causes.getByText("人が確定した根本原因")).toBeVisible();
    expect(
      causes.getByText("環境変数の削除").compareDocumentPosition(document.getElementById("C-1")!) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(card("C-1").getByText("正しい")).toBeVisible();
    expect(card("C-1").getByText("差分で確認した")).toBeVisible();
    expect(card("C-1").getByText("2026-12-13 12:00:00 JST")).toBeVisible();
    expect(card("C-2").queryByText("人の判定")).not.toBeInTheDocument();
  });

  it("確認できなかった点と人の判定がなければ、項目ごと表示しない", async () => {
    await show(withAnalysis({ open_questions: [] }));
    expect(card("C-1").getByText("環境変数の設定漏れ")).toBeVisible();
    for (const text of ["確認できなかった点", "人が確定した根本原因", "人の判定"]) {
      expect(screen.queryByText(text)).not.toBeInTheDocument();
    }
  });

  it("confidence の数値を表示しない", async () => {
    await show(makeIncident());
    expect(card("C-1").getByText("環境変数の設定漏れ")).toBeVisible();
    expect(document.body.textContent).not.toMatch(/0\.876|87\.6|88%|0\.321|32\.1|32%/);
  });
});

describe("推奨対応", () => {
  it("API の順に、危険度と関連する原因候補を付けて表示する", async () => {
    await show(makeIncident());
    const actions = section("推奨対応");
    expect(actions.getByText("提案です。システムは実行しません。")).toBeVisible();
    const items = actions.getAllByRole("listitem").map((item) => within(item));
    expect(items).toHaveLength(2);
    for (const text of ["差分を確認する", "環境変数を比べる", "確認のみ", "C-1"]) {
      expect(items[0]!.getByText(text)).toBeVisible();
    }
    expect(items[1]!.getByText("前の版に戻す")).toBeVisible();
    expect(items[1]!.getByText("承認が必要")).toBeVisible();
  });

  it("0 件なら、その旨を表示する", async () => {
    await show(withAnalysis({ recommended_actions: [] }));
    expect(section("推奨対応").getByText("推奨対応はありません")).toBeVisible();
  });

  it.each(["pending", "running", "failed"] as const)(
    "分析が %s なら、節を表示しない",
    async (status) => {
      await show(makeUnanalyzedIncident(status));
      expect(screen.getByRole("region", { name: "証拠" })).toBeVisible();
      expect(screen.queryByRole("region", { name: "推奨対応" })).not.toBeInTheDocument();
    },
  );
});

describe("証拠", () => {
  it("API の順に、共通の項目を表示する", async () => {
    const incident = makeIncident();
    await show(incident);
    expect(
      section("証拠")
        .getAllByRole("article")
        .map((a) => a.id),
    ).toEqual(["EV-1", "EV-2", "EV-3", "EV-4"]);
    for (const { id, title, summary, source } of incident.evidence) {
      for (const text of [id, title, summary, source]) {
        expect(card(id).getByText(text)).toBeVisible();
      }
    }
    expect(field(card("EV-1"), "観測")).toBe("2026-12-13 10:05:00 JST");
  });

  it("0 件なら、その旨を表示する", async () => {
    await show(makeUnanalyzedIncident("pending", { evidence: [], timeline: [] }));
    expect(section("証拠").getByText("証拠はまだありません")).toBeVisible();
  });

  it("証拠 ID が付いた URL を開くと、読み込みの後にその証拠へ移動する", async () => {
    // jsdom には scrollIntoView がない。
    const scrolled: string[] = [];
    Element.prototype.scrollIntoView = function () {
      scrolled.push(this.id);
    };
    window.location.hash = "#EV-3";
    await show(makeIncident());
    expect(scrolled).toEqual(["EV-3"]);
    expect(document.getElementById("EV-3")).toHaveFocus();
    // 読んでいる途中で「更新」しても、位置を動かさない。
    await click("更新");
    await request(1).respond(makeIncident());
    expect(scrolled).toEqual(["EV-3"]);
  });

  it("URL の # 以降が画面内の ID でなければ、移動しない", async () => {
    window.location.hash = "#EV-99";
    await show(makeIncident());
    expect(document.body).toHaveFocus();
  });

  it("メトリクスは、グラフと項目を表示する", async () => {
    await show(makeIncident());
    const metric = card("EV-1");
    expect(metric.getByRole("img", { name: "5xx の急増 のグラフ" })).toBeVisible();
    expect(field(metric, "メトリクス")).toBe("AWS/ApplicationELB HTTPCode_Target_5XX_Count");
    expect(field(metric, "ディメンション")).toBe(
      "LoadBalancer: app/shop-prod-alb/0123456789abcdef",
    );
    expect(field(metric, "統計")).toBe("Sum");
    expect(field(metric, "単位")).toBe("Count");
  });

  it("データポイントは、最初は閉じた表で確認できる", async () => {
    await show(makeIncident());
    const table = card("EV-1").getByText("データの表").closest("details")!;
    expect(table).not.toHaveAttribute("open");
    await userEvent.click(within(table).getByText("データの表"));
    expect(table).toHaveAttribute("open");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((row) => [...row.children].map((cell) => cell.textContent))).toEqual([
      ["2026-12-13 10:04:00 JST", "3"],
      ["2026-12-13 10:07:00 JST", "1,412"],
      ["2026-12-13 10:09:00 JST", "388"],
    ]);
  });

  it.each([
    ["範囲の前", "2026-12-13T01:03:59Z", false],
    ["範囲の始まり", "2026-12-13T01:04:00Z", true],
    ["範囲の終わり", "2026-12-13T01:09:00Z", true],
    ["範囲の後", "2026-12-13T01:09:01Z", false],
  ])("アラームの発火時刻が%sのとき、縦線の表示は %s → %s", async (_name, at, visible) => {
    const base = makeIncident();
    await show({ ...base, trigger: { ...base.trigger, state_changed_at: at } });
    const metric = card("EV-1");
    expect(metric.getByRole("img")).toBeVisible();
    expect(metric.queryAllByTestId("alarm-line")).toHaveLength(visible ? 1 : 0);
    expect(metric.queryAllByText(/^アラームの発火/)).toHaveLength(visible ? 1 : 0);
  });

  it("データポイントが 0 件なら「データがありません」と表示する", async () => {
    await show(withEvidence({ ...METRIC, datapoints: [] }));
    expect(card("EV-1").getByText("データがありません")).toBeVisible();
    expect(card("EV-1").queryByRole("img")).not.toBeInTheDocument();
  });

  it("CloudTrail は、イベントの項目を表示する", async () => {
    await show(makeIncident());
    const event = card("EV-2");
    expect(field(event, "イベント名")).toBe("UpdateService");
    expect(field(event, "サービス")).toBe("ecs.amazonaws.com");
    expect(field(event, "イベント ID")).toBe("event-id-1");
    expect(field(event, "実行者")).toBe("deploy-role/ci");
    expect(field(event, "対象リソース")).toBe("service/shop-api");
    expect(field(event, "リクエストの内容")).toContain('"taskDefinition": "shop-api:42"');
  });

  it("ログは、ロググループ、クエリ、時刻と本文を表示する", async () => {
    await show(makeIncident());
    const log = card("EV-3");
    expect(field(log, "ロググループ")).toBe("/ecs/shop-api");
    expect(field(log, "クエリ")).toBe("filter @message like /ERROR/");
    expect(log.getByText(/KeyError: PAYMENT_API_URL/)).toHaveTextContent(
      "2026-12-13 10:05:03 JST KeyError: PAYMENT_API_URL",
    );
  });

  it("リソースの状態は、名前、種類、キーと値の表を表示する", async () => {
    await show(makeIncident());
    const state = card("EV-4");
    expect(field(state, "リソース")).toBe("shop-api-tg");
    expect(field(state, "種類")).toBe("AWS::ElasticLoadBalancingV2::LoadBalancer");
    expect(state.getByRole("row", { name: "healthy 4" })).toBeVisible();
  });

  it("知らない種類でも、共通の項目を表示する", async () => {
    await show(withEvidence({ ...LOG, type: "trace" }));
    for (const text of ["例外の多発", "新しいタスクだけで発生", "CloudWatch Logs"]) {
      expect(card("EV-3").getByText(text)).toBeVisible();
    }
    expect(card("EV-3").queryByText("ロググループ")).not.toBeInTheDocument();
  });

  it.each([
    ["https://console.example.com/x", true],
    ["http://console.example.com/x", false],
    ["javascript:alert(1)", false],
    [null, false],
  ])("console_url が %s なら、リンクの表示は %s", async (console_url, visible) => {
    await show(withEvidence({ ...METRIC, console_url }));
    expect(card("EV-1").getByText("5xx の急増")).toBeVisible();
    const link = card("EV-1").queryByRole("link", { name: /AWS コンソールで開く/ });
    expect(link !== null).toBe(visible);
    if (link) {
      expect(link).toHaveAttribute("href", console_url);
      expect(link).toHaveAttribute("target", "_blank");
    }
  });

  it("ログに含まれる HTML タグを、文字として表示する", async () => {
    const line = { timestamp: "2026-12-13T01:05:03Z", message: "<script>x</script>" };
    await show(withEvidence({ ...LOG, lines: [line] }));
    expect(card("EV-3").getByText(/<script>x<\/script>/)).toBeVisible();
  });
});

describe("タイムライン", () => {
  it("古い順に、時刻、行為者、内容、証拠へのリンクを表示する", async () => {
    const incident = makeIncident();
    await show({ ...incident, timeline: [...incident.timeline].reverse() });
    const items = section("タイムライン")
      .getAllByRole("listitem")
      .map((item) => within(item));
    expect(items).toHaveLength(2);
    for (const text of ["2026-12-13 10:02:00 JST", "システム", "サービスが更新された"]) {
      expect(items[0]!.getByText(text)).toBeVisible();
    }
    expect(items[1]!.getByText("原因候補を提示した")).toBeVisible();
    expect(items[1]!.getByText("AI")).toBeVisible();
    const link = items[0]!.getByRole("link", { name: "EV-2" });
    expect(document.querySelector(link.getAttribute("href")!)).toBeVisible();
  });

  it("0 件なら、その旨を表示する", async () => {
    await show(makeIncident({ timeline: [] }));
    expect(section("タイムライン").getByText("記録はありません")).toBeVisible();
  });
});

describe("調査の情報", () => {
  it("アラーム、時間の範囲、分析、対象、更新時刻を表示する", async () => {
    await show(makeIncident());
    const info = section("調査の情報");
    expect(
      Object.fromEntries(
        info
          .getAllByRole("term")
          .map((term) => [term.textContent, term.nextElementSibling?.textContent]),
      ),
    ).toEqual({
      アラーム名: "shop-prod-alb-5xx",
      アラームの種類: "メトリクス",
      メトリクス: "AWS/ApplicationELB HTTPCode_Target_5XX_Count",
      式: "—",
      しきい値: "50",
      比較方法: "GreaterThanThreshold",
      "発火の理由 (文中の時刻は UTC)": "Threshold Crossed",
      調査した時間の範囲: "2026-12-13 09:08:00 JST 〜 2026-12-13 10:10:00 JST",
      分析の方法: "mock",
      "モデル ID": "—",
      分析の開始: "2026-12-13 10:08:10 JST",
      分析の終了: "2026-12-13 10:11:00 JST",
      "アカウント ID": "123456789012",
      リージョン: "ap-northeast-1",
      更新時刻: "2026-12-13 10:12:00 JST",
    });
  });

  it("値がない項目を — や未確定と表示する", async () => {
    const base = makeUnanalyzedIncident("pending", { evidence: [], timeline: [] });
    await show({
      ...base,
      trigger: {
        ...base.trigger,
        alarm_type: "composite",
        namespace: null,
        metric_name: null,
        expression: "ALARM(a) AND ALARM(b)",
        threshold: null,
        comparison: null,
      },
      investigation_window: { ...base.investigation_window, end: null },
    });
    const info = section("調査の情報");
    expect(field(info, "アラームの種類")).toBe("複合");
    expect(field(info, "メトリクス")).toBe("—");
    expect(field(info, "式")).toBe("ALARM(a) AND ALARM(b)");
    expect(field(info, "しきい値")).toBe("—");
    expect(field(info, "比較方法")).toBe("—");
    expect(field(info, "調査した時間の範囲")).toBe("2026-12-13 09:08:00 JST 〜 未確定");
  });

  it("調査の判断に使わない値を表示しない", async () => {
    await show(makeIncident());
    expect(section("調査の情報").getByText("更新時刻")).toBeVisible();
    expect(document.body.textContent).not.toMatch(
      /dedup-key-value|alb_5xx_increase|change_detected|10:08:05/,
    );
  });
});
