"""YouTubeから絵のチュートリアル候補を集めて、GitHubのIssueにする。

使い方:
  python scripts/collect_youtube.py            # 収集して Issue を作る（Actions から毎日実行）
  python scripts/collect_youtube.py --dry-run  # Issue を作らず、候補を画面に出すだけ
  python scripts/collect_youtube.py --check    # sources.json のチャンネルが見つかるかだけ確認

必要な環境変数:
  YOUTUBE_API_KEY    YouTube Data API v3 のキー
  GITHUB_TOKEN       Issue 作成用（Actions では自動で入る）
  GITHUB_REPOSITORY  owner/repo（Actions では自動で入る）

APIの使用量（1日の上限 10,000）:
  チャンネル新着 = 1チャンネル約2、キーワード検索 = 1回100、動画詳細 = 50本ごとに1
  → 初期設定（8チャンネル＋キーワード2個＋人気講座6個）で1日約820。
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "collect" / "sources.json"
SEEN = ROOT / "collect" / "seen.json"
DATA = ROOT / "data.json"

YT = "https://www.googleapis.com/youtube/v3/"
LABEL = "候補"


# ---------- 通信 ----------

def http_json(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:500]
        raise RuntimeError(f"HTTP {e.code} {url.split('?')[0]}: {msg}") from None


def yt(endpoint, **params):
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    return http_json(YT + endpoint + "?" + urllib.parse.urlencode(params))


def gh(path, method="GET", body=None):
    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    return http_json(f"https://api.github.com/repos/{repo}/{path}", method, body, headers)


# ---------- YouTube ----------

def resolve_channel(ch):
    """チャンネルの uploads プレイリストIDと名前・登録者数を返す。見つからなければ None。"""
    if ch.get("id"):
        res = yt("channels", part="snippet,contentDetails,statistics", id=ch["id"])
    else:
        res = yt("channels", part="snippet,contentDetails,statistics", forHandle=ch["handle"])
    items = res.get("items") or []
    if not items:
        return None
    it = items[0]
    return {
        "id": it["id"],
        "title": it["snippet"]["title"],
        "handle": it["snippet"].get("customUrl", ch.get("handle", "")),
        "subs": int(it.get("statistics", {}).get("subscriberCount", 0) or 0),
        "uploads": it["contentDetails"]["relatedPlaylists"]["uploads"],
    }


def channel_recent(info, since):
    res = yt("playlistItems", part="contentDetails", playlistId=info["uploads"], maxResults=15)
    ids = []
    for it in res.get("items", []):
        pub = it["contentDetails"].get("videoPublishedAt")
        if pub and pub >= since:
            ids.append(it["contentDetails"]["videoId"])
    return ids


def keyword_search(kw, since=None, order="relevance", max_results=15):
    params = dict(part="id", type="video", q=kw["q"], maxResults=max_results, order=order,
                  relevanceLanguage=kw.get("lang", "en"), safeSearch="strict")
    if since:
        params["publishedAfter"] = since
    if kw.get("region"):
        params["regionCode"] = kw["region"]
    res = yt("search", **params)
    return [it["id"]["videoId"] for it in res.get("items", [])]


def video_details(ids):
    out = {}
    for i in range(0, len(ids), 50):
        res = yt("videos", part="snippet,contentDetails,statistics", id=",".join(ids[i:i + 50]))
        for it in res.get("items", []):
            out[it["id"]] = it
    return out


def iso_duration(s):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def fmt_views(n):
    if n >= 10000:
        return f"{n / 10000:.1f}万回".replace(".0万", "万")
    return f"{n:,}回"


def fmt_subs(n):
    if n >= 10000:
        return f"約{n / 10000:.1f}万".replace(".0万", "万")
    return f"約{n:,}"


def vstats(v):
    """再生数・高評価数・高評価率（高評価÷再生数）。高評価が非公開の動画は likes=None。"""
    st = v.get("statistics", {})
    views = int(st.get("viewCount", 0) or 0)
    likes = int(st["likeCount"]) if st.get("likeCount") is not None else None
    rate = (likes / views) if (likes is not None and views) else None
    return views, likes, rate


def fmt_rate(rate):
    return f"高評価{rate * 100:.1f}%" if rate is not None else "高評価非公開"


def fmt_dur(sec):
    return f"{sec // 60}:{sec % 60:02d}"


# ---------- 既存データ ----------

def known_video_ids():
    """data.json に収録済みの YouTube 動画IDと、過去に Issue にした動画ID。"""
    ids = set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    pat = re.compile(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})")
    for e in data["entries"]:
        for u in (e.get("url"), e.get("url2")):
            m = pat.search(u or "")
            if m:
                ids.add(m.group(1))
    return ids


def known_creators():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["creators"]}, {t["id"] for t in data["topics"]}


# ---------- Issue ----------

def issue_body(v, src, ch_info):
    sn, st = v["snippet"], v.get("statistics", {})
    vid = v["id"]
    views, likes, rate = vstats(v)
    sec = iso_duration(v["contentDetails"]["duration"])
    desc = re.sub(r"\s+", " ", sn.get("description", "")).strip()
    if len(desc) > 200:
        desc = desc[:199] + "…"
    thumb = (sn.get("thumbnails", {}).get("high") or sn.get("thumbnails", {}).get("default") or {}).get("url", "")
    meta = {
        "video_id": vid,
        "url": f"https://www.youtube.com/watch?v={vid}",
        "title": sn["title"],
        "channel_id": sn["channelId"],
        "channel_title": sn["channelTitle"],
        "channel_handle": (ch_info or {}).get("handle", ""),
        "channel_subs": fmt_subs(ch_info["subs"]) if ch_info else "",
        "published": sn["publishedAt"][:10],
        "views": fmt_views(views),
        "likes": likes,
        "like_rate": fmt_rate(rate),
        "comments": int(st.get("commentCount", 0) or 0),
        "duration": fmt_dur(sec),
        "lang": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "",
        "source": src["label"],
        "topic_hint": src.get("topic_hint", ""),
    }
    return f"""[![thumbnail]({thumb})](https://www.youtube.com/watch?v={vid})

**{sn['title']}**
{sn['channelTitle']} · {meta['views']} · 👍{likes if likes is not None else '非公開'}（{meta['like_rate']}） · 💬{meta['comments']} · {meta['duration']} · {meta['published']}
▶ https://www.youtube.com/watch?v={vid}

> {desc}

見つけた経路：{src['label']}　／　テーマの目安：{src.get('topic_hint') or '—'}

---
良ければラベル「**採用**」をつける → Claudeが要約してプルリクを作ります。
いらなければ、このIssueをClose。

<!-- eno-map-candidate
{json.dumps(meta, ensure_ascii=False, indent=1)}
-->
"""


def ensure_labels():
    for name, color, desc in [(LABEL, "c4baff", "自動収集された講座の候補"),
                              ("採用", "4d49fc", "これをつけるとClaudeが講座に追加するプルリクを作る")]:
        try:
            gh("labels", "POST", {"name": name, "color": color, "description": desc})
        except RuntimeError as e:
            if "422" not in str(e):  # 422 = すでにある
                raise


# ---------- メイン ----------

def main():
    args = set(sys.argv[1:])
    dry = "--dry-run" in args
    cfg = json.loads(SOURCES.read_text(encoding="utf-8"))
    s = cfg["settings"]
    now = dt.datetime.now(dt.timezone.utc)
    ch_since = (now - dt.timedelta(days=s["channel_lookback_days"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    kw_since = (now - dt.timedelta(days=s["keyword_lookback_days"])).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 1) チャンネルの新着（優先）
    picked = []  # (video_id, source)
    ch_by_id = {}
    calls, errors = 0, 0
    for ch in cfg["channels"]:
        label = ch.get("name") or ch.get("handle")
        calls += 1
        try:
            info = resolve_channel(ch)
        except RuntimeError as e:
            errors += 1
            print(f"::warning::{label}: {e}")
            continue
        if not info:
            print(f"::warning::チャンネルが見つかりません: {label} ({ch.get('handle') or ch.get('id')}) → sources.json に id（UC〜）を書いてください")
            continue
        ch_by_id[info["id"]] = info
        if "--check" in args:
            print(f"OK  {label:20s} → {info['title']} / {info['handle']} / {info['id']} / 登録者{fmt_subs(info['subs'])}")
            continue
        for vid in channel_recent(info, ch_since):
            picked.append((vid, {"label": f"チャンネル新着：{info['title']}", "topic_hint": ch.get("topic_hint", ""),
                                 "priority": 0}))
    if "--check" in args:
        return

    # 2) キーワード検索（日替わりで数個）
    kws = cfg["keywords"]
    n = s["keywords_per_run"]
    start = (now.timetuple().tm_yday * n) % max(len(kws), 1)
    for kw in [kws[(start + i) % len(kws)] for i in range(min(n, len(kws)))]:
        calls += 1
        try:
            for vid in keyword_search(kw, kw_since):
                picked.append((vid, {"label": f"キーワード：{kw['q']}", "topic_hint": kw.get("topic_hint", ""),
                                     "priority": 1}))
        except RuntimeError as e:
            errors += 1
            print(f"::warning::検索失敗 {kw['q']}: {e}")

    # 3) 世界中の人気講座（投稿日を問わず再生数の多い順。日替わりで数個）
    pop = cfg.get("popular") or {}
    pq = pop.get("queries") or []
    pn = min(pop.get("per_run", 0), len(pq))
    pstart = (now.timetuple().tm_yday * pn) % max(len(pq), 1)
    for kw in [pq[(pstart + i) % len(pq)] for i in range(pn)]:
        calls += 1
        try:
            for vid in keyword_search(kw, order="viewCount", max_results=25):
                picked.append((vid, {"label": f"人気講座：{kw['q']}", "topic_hint": kw.get("topic_hint", ""),
                                     "priority": 2}))
        except RuntimeError as e:
            errors += 1
            print(f"::warning::検索失敗 {kw['q']}: {e}")

    # APIが1回も成功しなかったら、緑のまま終わらず失敗（赤）にする
    if calls and errors == calls:
        print("::error::YouTube APIへの呼び出しがすべて失敗しました。APIキー（YOUTUBE_API_KEY）と、"
              "Google Cloudで YouTube Data API v3 が有効か・キーの「APIの制限」を確認してください。")
        sys.exit(1)

    # 4) 重複・既知を除いて詳細を取得
    seen = known_video_ids()
    uniq = {}
    for vid, src in picked:
        if vid not in seen and vid not in uniq:
            uniq[vid] = src
    details = video_details(list(uniq)) if uniq else {}

    cands = []
    for vid, src in uniq.items():
        v = details.get(vid)
        if not v:
            continue
        sec = iso_duration(v["contentDetails"]["duration"])
        views, likes, rate = vstats(v)
        if not (s["min_duration_sec"] <= sec <= s["max_duration_sec"]):
            continue
        if v["snippet"].get("liveBroadcastContent") != "none":
            continue
        if src["priority"] == 1 and views < s["keyword_min_views"]:
            continue
        if src["priority"] == 2 and views < pop.get("min_views", 100000):
            continue
        # 新着（priority 0）は再生がまだ少ないので率で落とさない。検索結果は高評価率の低いものを除く
        if src["priority"] >= 1 and rate is not None and rate < s.get("min_like_rate", 0):
            continue
        # 並び順：新着は再生数、検索・人気講座は高評価の数（非公開なら再生数×2%とみなす）
        key = views if src["priority"] == 0 else (likes if likes is not None else views * 0.02)
        cands.append((src["priority"], -key, vid, src, v))
    cands.sort()
    cands = ([c for c in cands if c[0] < 2][: s["max_issues_per_run"]]
             + [c for c in cands if c[0] == 2][: pop.get("max_issues", 0)])

    print(f"候補 {len(cands)} 件（収集 {len(picked)} → 新規 {len(uniq)}）")
    if dry:
        for _, _, vid, src, v in cands:
            views, likes, rate = vstats(v)
            print(f"- {fmt_views(views)}・{fmt_rate(rate)} | {v['snippet']['title']} / {v['snippet']['channelTitle']} / {src['label']}")
        return

    if cands:
        ensure_labels()
    created = []
    for _, _, vid, src, v in cands:
        views, likes, rate = vstats(v)
        title = f"[候補] {fmt_views(views)}・{fmt_rate(rate)} | {v['snippet']['title']}"[:240]
        res = gh("issues", "POST", {"title": title, "body": issue_body(v, src, ch_by_id.get(v["snippet"]["channelId"])),
                                    "labels": [LABEL]})
        created.append(vid)
        print(f"Issue #{res.get('number')}: {title}")

    # 5) 一度Issueにした動画は二度と出さない
    all_seen = sorted((set(json.loads(SEEN.read_text(encoding="utf-8"))) if SEEN.exists() else set()) | set(created))
    SEEN.write_text(json.dumps(all_seen, indent=0) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
