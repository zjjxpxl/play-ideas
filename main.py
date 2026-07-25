"""
每日赚钱/创业点子生成器
- 抓取一手信息:Product Hunt / Hacker News / Indie Hackers / Reddit
- 用 GitHub Models API(免费)智能总结排序
- 生成 HTML 报告 + 飞书推送摘要
"""
import os
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import feedparser
import requests

# ====== 配置 ======
FEISHU_WEBHOOK = os.environ.get("FEISHU_WEBHOOK_URL", "")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")  # GitHub Actions 自带
TZ_CN = timezone(timedelta(hours=8))
TODAY = datetime.now(TZ_CN).strftime("%Y-%m-%d")

# GitHub Models API endpoint
GH_MODELS_URL = "https://models.inference.ai.azure.com/chat/completions"

# ====== 数据抓取 ======
def fetch_producthunt():
    """Product Hunt 每日 Top"""
    try:
        r = requests.get("https://www.producthunt.com/feed", timeout=15)
        feed = feedparser.parse(r.content)
        items = []
        for entry in feed.entries[:15]:
            items.append({
                "title": entry.title,
                "url": entry.link,
                "summary": re.sub(r"<[^>]+>", "", entry.get("summary", ""))[:300],
                "source": "Product Hunt",
            })
        return items
    except Exception as e:
        print(f"[PH ERROR] {e}", file=sys.stderr)
        return []


def fetch_hackernews():
    """Hacker News 今日 Top + Show HN"""
    try:
        ids = requests.get(
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            timeout=10
        ).json()[:30]
        items = []
        for hid in ids:
            d = requests.get(
                f"https://hacker-news.firebaseio.com/v0/item/{hid}.json",
                timeout=10
            ).json()
            if not d or "url" not in d:
                continue
            items.append({
                "title": d.get("title", ""),
                "url": d.get("url", f"https://news.ycombinator.com/item?id={hid}"),
                "summary": "",
                "source": "Hacker News",
                "score": d.get("score", 0),
            })
        # 取分高的
        items.sort(key=lambda x: x.get("score", 0), reverse=True)
        return items[:12]
    except Exception as e:
        print(f"[HN ERROR] {e}", file=sys.stderr)
        return []


def fetch_indiehackers():
    """Indie Hackers 最新帖子"""
    try:
        r = requests.get("https://www.indiehackers.com/feed", timeout=15)
        feed = feedparser.parse(r.content)
        items = []
        for entry in feed.entries[:15]:
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", ""))[:300]
            # 只取看起来像"实战/收入"类的
            keywords = ["revenue", "mrr", "launch", "build", "side", "income", "profit", "earning"]
            if any(kw in (entry.title + summary).lower() for kw in keywords):
                items.append({
                    "title": entry.title,
                    "url": entry.link,
                    "summary": summary,
                    "source": "Indie Hackers",
                })
        return items[:10]
    except Exception as e:
        print(f"[IH ERROR] {e}", file=sys.stderr)
        return []


def fetch_reddit_sidehustle():
    """Reddit r/SideProject + r/Entrepreneur"""
    items = []
    for sub in ["SideProject", "Entrepreneur", "IndieHackers"]:
        try:
            r = requests.get(
                f"https://www.reddit.com/r/{sub}/top.json?t=day&limit=8",
                headers={"User-Agent": "DailyIdeasBot/1.0"},
                timeout=10,
            ).json()
            for child in r.get("data", {}).get("children", []):
                d = child["data"]
                items.append({
                    "title": d.get("title", ""),
                    "url": "https://reddit.com" + d.get("permalink", ""),
                    "summary": d.get("selftext", "")[:300],
                    "source": f"Reddit r/{sub}",
                    "score": d.get("score", 0),
                })
        except Exception as e:
            print(f"[R/{sub} ERROR] {e}", file=sys.stderr)
    items.sort(key=lambda x: x.get("score", 0), reverse=True)
    return items[:10]


# ====== LLM 总结 ======
def call_github_models(prompt: str, max_tokens: int = 2000) -> str:
    """调用 GitHub Models API (免费)"""
    if not GITHUB_TOKEN:
        return ""
    try:
        r = requests.post(
            GH_MODELS_URL,
            headers={
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Content-Type": "application/json",
            },
            json={
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": "你是一名精明的创业/副业分析师,擅长从信息中发现赚钱机会。"},
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": max_tokens,
                "temperature": 0.6,
            },
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"[LLM ERROR] {e}", file=sys.stderr)
        return ""


def select_and_summarize(raw_items: list) -> list:
    """让 LLM 从候选里挑 6 个最值得看的 + 总结"""
    if not raw_items:
        return []
    # 构造 prompt
    candidates = "\n\n".join(
        f"[{i+1}] 来源: {it.get('source')} | 标题: {it.get('title')} | 摘要: {it.get('summary', '')[:200]} | 链接: {it.get('url')}"
        for i, it in enumerate(raw_items[:30])
    )
    prompt = f"""从下面候选列表里,选出 6 个"最值得做副业/创业参考"的项目/案例/趋势。

要求:
1. 优先选有真实收入数字、能学到商业模式的,而不是纯技术新闻
2. 优先选国内/全球都可借鉴的,而非纯海外小众
3. 6 个里最好覆盖:1 个大厂动作、2 个 AI 工具/产品、2 个独立开发者真实案例、1 个趋势信号

返回严格的 JSON 数组,每个元素包含:
- rank (1-6)
- title (中文,精炼)
- one_liner (一句话,15-25 字,吸引人)
- why (为什么值得关注,2-3 句话,80-120 字,具体不要空话)
- source
- url

候选列表:
{candidates}

只返回 JSON,不要其他文字。"""

    result = call_github_models(prompt, max_tokens=2500)
    if not result:
        # fallback: 直接取前 6 个
        return [
            {
                "rank": i + 1,
                "title": it.get("title", "")[:60],
                "one_liner": it.get("summary", "")[:80] or "点击查看详情",
                "why": "今日热门,值得关注。",
                "source": it.get("source", ""),
                "url": it.get("url", ""),
            }
            for i, it in enumerate(raw_items[:6])
        ]
    # 解析 JSON
    try:
        # 抓 JSON 部分
        match = re.search(r"\[.*\]", result, re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except Exception as e:
        print(f"[JSON parse error] {e}", file=sys.stderr)
    return []


# ====== 生成 HTML ======
def generate_html(items: list, stats: dict) -> str:
    cards = ""
    for it in items:
        cards += f"""
  <div class="card">
    <span class="rank">{it.get('rank', '')}</span>
    <h2>{it.get('title', '')}</h2>
    <div class="source">📍 来源: <b>{it.get('source', '')}</b></div>
    <div class="summary-line"><b>💡 一句话:</b> {it.get('one_liner', '')}</div>
    <div class="why"><b>为什么值得关注:</b><br>{it.get('why', '')}</div>
    <div class="actions">
      <a class="btn" href="{it.get('url', '#')}" target="_blank">🔗 查看原始链接</a>
    </div>
  </div>"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>💰 每日赚钱/创业点子 · {TODAY}</title>
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
  background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
  color: #e8e8f0; min-height: 100vh; padding: 24px 16px 60px; line-height: 1.6;
}}
.container {{ max-width: 880px; margin: 0 auto; }}
.header {{ text-align: center; padding: 32px 0 24px;
  border-bottom: 1px solid rgba(255,255,255,0.08); margin-bottom: 32px; }}
.header h1 {{
  font-size: 32px;
  background: linear-gradient(90deg, #f093fb, #f5576c, #fda085);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  margin-bottom: 8px;
}}
.header .date {{ color: #a0a0b8; font-size: 14px; margin-bottom: 16px; }}
.header .summary {{
  background: rgba(255,255,255,0.04);
  border-left: 3px solid #f5576c;
  padding: 14px 18px; border-radius: 6px; font-size: 14px;
  color: #d0d0e0; text-align: left; margin: 16px auto 0; max-width: 720px;
}}
.card {{
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 14px; padding: 24px; margin-bottom: 20px;
  transition: all 0.3s;
}}
.card:hover {{
  border-color: rgba(245, 87, 108, 0.4);
  transform: translateY(-2px);
  box-shadow: 0 8px 30px rgba(245, 87, 108, 0.1);
}}
.card .rank {{
  display: inline-block;
  background: linear-gradient(135deg, #f093fb, #f5576c);
  color: #fff; width: 32px; height: 32px; border-radius: 50%;
  text-align: center; line-height: 32px; font-weight: bold;
  margin-right: 12px; font-size: 14px;
}}
.card h2 {{ display: inline-block; font-size: 20px; color: #fff; vertical-align: middle; }}
.card .source {{ font-size: 12px; color: #8a8aa0; margin: 12px 0 8px; }}
.summary-line {{
  background: rgba(255, 200, 100, 0.08);
  border-left: 3px solid #ffc864;
  padding: 12px 14px; border-radius: 4px; margin: 12px 0; font-size: 14px; color: #ffe0b0;
}}
.why {{
  margin: 12px 0; padding-left: 16px;
  border-left: 2px solid rgba(255,255,255,0.15);
  font-size: 14px; color: #c8c8d8;
}}
.actions {{ margin-top: 16px; }}
.btn {{
  display: inline-block;
  background: linear-gradient(135deg, #f5576c, #f093fb);
  color: #fff; text-decoration: none; padding: 9px 16px;
  border-radius: 8px; font-size: 13px; font-weight: 500;
}}
.stats {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px; margin: 16px 0;
}}
.stat {{
  background: rgba(255,255,255,0.04); padding: 12px;
  border-radius: 8px; text-align: center;
}}
.stat .num {{ font-size: 20px; color: #ffb88c; font-weight: bold; }}
.stat .label {{ font-size: 11px; color: #8a8aa0; margin-top: 4px; }}
.footer {{
  text-align: center; color: #606078; font-size: 12px;
  margin-top: 40px; padding-top: 20px;
  border-top: 1px solid rgba(255,255,255,0.05);
}}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>💰 每日赚钱/创业点子</h1>
    <div class="date">📅 {TODAY} · 早上 7:30 自动推送</div>
    <div class="summary">
      <b>今日速览:</b> 精选 {len(items)} 个值得你深入了解的方向,数据全部来自 Product Hunt / Hacker News / Indie Hackers 等一手来源,无二手公众号内容。
    </div>
  </div>
{cards}
  <div class="stats">
    <div class="stat"><div class="num">{len(items)}</div><div class="label">精选点子</div></div>
    <div class="stat"><div class="num">{stats.get('sources', 0)}</div><div class="label">一手信息源</div></div>
    <div class="stat"><div class="num">{stats.get('candidates', 0)}</div><div class="label">扫描原始素材</div></div>
    <div class="stat"><div class="num">0</div><div class="label">二手公众号</div></div>
  </div>
  <div class="footer">
    📡 数据源: Product Hunt · Hacker News · Indie Hackers · Reddit<br>
    🤖 AI 智能筛选 + 人工优先级排序 · 每天早上 7:30 推送<br>
    💌 想看哪个方向,告诉我,我再深挖
  </div>
</div>
</body>
</html>"""
    return html


# ====== 飞书推送 ======
def send_feishu(items: list, report_url: str):
    """推送到飞书群"""
    if not FEISHU_WEBHOOK:
        print("[FEISHU] No webhook configured, skip")
        return
    lines = [f"**💰 每日赚钱/创业点子 · {TODAY}**\n"]
    for it in items[:6]:
        lines.append(f"**{it.get('rank')}. {it.get('title')}**")
        lines.append(f"> 💡 {it.get('one_liner')}")
        lines.append(f"> 📍 {it.get('source')} | [查看详情]({it.get('url')})\n")
    if report_url:
        lines.append(f"📊 [完整 HTML 报告]({report_url})")
    payload = {"msg_type": "interactive", "card": {
        "header": {
            "title": {"tag": "plain_text", "content": f"💰 每日赚钱点子 · {TODAY}"},
            "template": "red",
        },
        "elements": [
            {"tag": "markdown", "content": "\n".join(lines)},
        ],
    }}
    try:
        r = requests.post(FEISHU_WEBHOOK, json=payload, timeout=10)
        if r.status_code == 200:
            print(f"[FEISHU] ✅ Sent {len(items)} items")
        else:
            print(f"[FEISHU] ❌ {r.status_code}: {r.text}")
    except Exception as e:
        print(f"[FEISHU ERROR] {e}", file=sys.stderr)


# ====== 主流程 ======
def main():
    print(f"=== 每日赚钱点子生成 · {TODAY} ===")

    print("📡 抓取数据源...")
    ph = fetch_producthunt()
    hn = fetch_hackernews()
    ih = fetch_indiehackers()
    rd = fetch_reddit_sidehustle()

    all_items = ph + hn + ih + rd
    print(f"   抓取到 {len(all_items)} 条候选")
    print(f"   PH={len(ph)} HN={len(hn)} IH={len(ih)} Reddit={len(rd)}")

    if not all_items:
        print("❌ 没有抓到任何数据,跳过本次")
        return

    print("🤖 AI 筛选 + 总结...")
    selected = select_and_summarize(all_items)
    print(f"   选出 {len(selected)} 条")

    if not selected:
        print("❌ AI 没选出来,跳过")
        return

    # 生成 HTML
    out_dir = Path("report")
    out_dir.mkdir(exist_ok=True)
    html = generate_html(selected, stats={
        "sources": 4,
        "candidates": len(all_items),
    })
    html_path = out_dir / f"{TODAY}.html"
    html_path.write_text(html, encoding="utf-8")
    # 同时存个 latest
    (out_dir / "latest.html").write_text(html, encoding="utf-8")
    print(f"📝 报告已生成: {html_path}")

    # 飞书推送
    report_url = os.environ.get("REPORT_URL", "")
    send_feishu(selected, report_url)

    # 存个 JSON 供其他系统用
    (out_dir / f"{TODAY}.json").write_text(
        json.dumps(selected, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("✅ 完成!")


if __name__ == "__main__":
    main()
