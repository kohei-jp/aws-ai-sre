"""インフラ構成図 (infrastructure.svg) を生成する。

SVG は座標の羅列で差分が読めないため、直接編集せず、このスクリプトを直して生成し直す。
サービスは node()、線は line()、線の説明は label() で置く。C は列の x 座標、R は行の y 座標。

使い方 (リポジトリのルートで実行する):
    npm install --prefix /tmp/aws-icons aws-icons@3.3.0
    python3 docs/images/generate_infrastructure.py /tmp/aws-icons

生成した後は、ブラウザで開き、文字や線が重なっていないことを確かめる。
"""

import re
import sys
from pathlib import Path

if len(sys.argv) != 2:
    sys.exit("使い方: python3 docs/images/generate_infrastructure.py <aws-icons を入れたディレクトリ>")
ICONS = Path(sys.argv[1]) / "node_modules/aws-icons/icons/architecture-service"
OUT = Path(__file__).with_name("infrastructure.svg")

C = [85, 315, 510, 700, 890, 1085, 1300, 1475]
R = [0, 170, 315, 460, 650, 830]
W, H, S = 1590, 1035, 56
icons = {
    "cloudfront": "AmazonCloudFront", "budgets": "AWSBudgets", "s3": "AmazonSimpleStorageService",
    "cognito": "AmazonCognito", "apigw": "AmazonAPIGateway", "lambda": "AWSLambda",
    "dynamodb": "AmazonDynamoDB", "elb": "ElasticLoadBalancing", "cloudwatch": "AmazonCloudWatch",
    "eventbridge": "AmazonEventBridge", "sqs": "AmazonSimpleQueueService",
    "sns": "AmazonSimpleNotificationService", "bedrock": "AmazonBedrock",
}
o = []
o.append(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="title desc">
<title id="title">AWS AI SRE のインフラ構成図</title>
<desc id="desc">利用者、画面と API、アラームの取込、通知、Step 3 の調査の構成。</desc>
<style>
  text {{ font-family: "Hiragino Sans", "Noto Sans JP", "Yu Gothic", Meiryo, sans-serif; fill: #1e293b; }}
  .name {{ font-size: 16px; font-weight: 600; text-anchor: middle; }}
  .sub {{ font-size: 13px; fill: #64748b; text-anchor: middle; }}
  .frame {{ font-size: 15px; font-weight: 600; }}
  .label {{ font-size: 13px; fill: #475569; }}
  .line {{ fill: none; stroke: #475569; stroke-width: 1.75; stroke-linejoin: miter; }}
  .future {{ stroke: #94a3b8; stroke-dasharray: 6 5; }}
</style>
<defs>
<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="#475569"/></marker>
<marker id="arrow-future" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="#94a3b8"/></marker>''')
for k, f in icons.items():
    s = (ICONS / f"{f}.svg").read_text(encoding="utf-8")
    vb = re.search(r'viewBox="([^"]+)"', s).group(1)
    body = re.search(r"<svg[^>]*>(.*)</svg>", s, re.S).group(1)
    body = re.sub(r'\bid="([^"]+)"', rf'id="{k}-\1"', body)
    body = re.sub(r"url\(#([^)]+)\)", rf"url(#{k}-\1)", body)
    body = re.sub(r"<title>.*?</title>", "", body, flags=re.S)
    o.append(f'<symbol id="{k}" viewBox="{vb}">{re.sub(chr(10)+" *", "", body)}</symbol>')
o.append("</defs>")
o.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')

def frame(x1, y1, x2, y2, title, stroke, fill="none", dash="", color="#1e293b"):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    o.append(f'<rect x="{x1}" y="{y1}" width="{x2-x1}" height="{y2-y1}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{d}/>')
    o.append(f'<text class="frame" x="{x1+14}" y="{y1+25}" style="fill:{color}">{title}</text>')

def node(icon, c, r, name, sub):
    x, y = C[c], R[r]
    o.append(f'<use href="#{icon}" x="{x-S//2}" y="{y-S//2}" width="{S}" height="{S}"/>')
    text(x, y, name, sub)

def text(x, y, name, sub):
    o.append(f'<text class="name" x="{x}" y="{y+50}">{name}</text>')
    o.append(f'<text class="sub" x="{x}" y="{y+70}">{sub}</text>')

def line(d, future=False, head=True):
    m = f' marker-end="url(#arrow{"-future" if future else ""})"' if head else ""
    o.append(f'<path class="line{" future" if future else ""}" d="{d}"{m}/>')

def label(x, y, t, anchor="middle"):
    o.append(f'<text class="label" x="{x}" y="{y}" text-anchor="{anchor}">{t}</text>')

h = S // 2 + 8
o.append("<!-- 枠 -->")
frame(190, 30, 1570, 970, "AWS アカウント", "#1e293b")
frame(405, 70, 1550, 945, "東京リージョン (ap-northeast-1)", "#94a3b8", "#f8fafc")
frame(425, R[4]-75, 780, R[4]+88, "監視対象 (既存)", "#cbd5e1", "#ffffff")
frame(1210, R[4]-75, 1535, R[5]+88, "Step 3 で追加", "#94a3b8", "#ffffff", "6 5", "#64748b")

o.append("<!-- 線 -->")
ux = C[0] + 40
t = 165
line(f"M{ux} {R[2]}H{C[2]-h}")
line(f"M{t} {R[2]}V{R[1]}H{C[1]-h}")
line(f"M{t} {R[2]}V{R[3]}H{C[2]-h}")
line(f"M{C[1]+h} {R[1]}H{C[2]-h}")
line(f"M{C[2]+h} {R[3]}H{C[3]-h}")
line(f"M{C[3]+h} {R[3]}H{C[5]-h}")
for a in (2, 3, 4):
    line(f"M{C[a]+h} {R[4]}H{C[a+1]-h}")
line(f"M{C[5]} {R[4]-h}V{R[3]+82}")
line(f"M{C[3]} {R[4]+82}V{R[5]-h}")
line(f"M{C[5]} {R[4]+82}V{R[5]-h}")
line(f"M{C[5]-h} {R[5]}H{C[4]+h}")
line(f"M{C[4]-h} {R[5]}H{C[3]+h}")
line(f"M{C[3]-h} {R[5]}H{ux}")
line(f"M{C[5]+h} {R[4]}H{C[6]-h}", True)
line(f"M{C[6]+h} {R[4]}H{C[7]-h}", True)
line(f"M{C[7]} {R[4]-h}V{R[3]}H{C[5]+h}", True)
line(f"M{C[7]} {R[4]+82}V{R[5]-h}", True)
line(f"M{C[7]} {R[4]+112}H{C[6]}V{R[5]-h}", True)

o.append("<!-- 線の説明 -->")
label(236, R[1]-10, "画面を開く")
label(290, R[2]-10, "ログイン")
label(290, R[3]-10, "データの取得と更新")
label(820, R[4]-10, "状態変化")
label(C[3]+10, R[4]+108, "発火・復旧", "start")
label(C[5]+10, R[4]+108, "失敗", "start")
label((C[4]+C[5])//2, R[5]-10, "滞留")
label(290, R[5]-10, "メール")

o.append("<!-- 利用者 -->")
x, y = C[0], R[2]
o.append(f'<g fill="none" stroke="#1e293b" stroke-width="2.5"><circle cx="{x}" cy="{y-13}" r="11"/><path d="M{x-22} {y+24}V{y+20}A16 16 0 0 1 {x-6} {y+5}H{x+6}A16 16 0 0 1 {x+22} {y+20}V{y+24}z"/></g>')
text(x, y, "利用者", "ブラウザ")
y = R[5]
o.append(f'<g fill="none" stroke="#1e293b" stroke-width="2.5"><rect x="{x-26}" y="{y-18}" width="52" height="36"/><path d="M{x-26} {y-18}L{x} {y+4}L{x+26} {y-18}"/></g>')
text(x, y, "利用者", "メール")

o.append("<!-- AWS サービス -->")
node("cloudfront", 1, 1, "CloudFront", "画面の配信")
node("budgets", 1, 4, "AWS Budgets", "月額費用をメールで通知")
node("s3", 2, 1, "S3", "画面のファイル")
node("cognito", 2, 2, "Cognito", "ログイン")
node("apigw", 2, 3, "API Gateway", "トークンの検証")
node("lambda", 3, 3, "Lambda", "api")
node("dynamodb", 5, 3, "DynamoDB", "Incident の保存")
node("elb", 2, 4, "ALB など", "メトリクスを出力")
node("cloudwatch", 3, 4, "CloudWatch Alarm", "異常の検知")
node("eventbridge", 4, 4, "EventBridge", "イベントの受信")
node("lambda", 5, 4, "Lambda", "ingest")
node("sns", 3, 5, "SNS", "メール通知")
node("cloudwatch", 4, 5, "CloudWatch Alarm", "本システムの監視")
node("sqs", 5, 5, "SQS", "失敗したイベント")
node("sqs", 6, 4, "SQS", "調査の依頼")
node("lambda", 7, 4, "Lambda", "investigate")
node("bedrock", 6, 5, "Bedrock", "AI 分析")
node("s3", 7, 5, "S3", "証拠の生データ")

o.append("<!-- 凡例 -->")
line(f"M190 1005H240")
label(252, 1010, "Step 2 で作る", "start")
line(f"M380 1005H430", True)
label(442, 1010, "Step 3 で追加する", "start")
o.append("</svg>")
OUT.write_text("\n".join(o) + "\n", encoding="utf-8")
