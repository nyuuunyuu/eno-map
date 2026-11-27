"""data.json から、検索エンジン向けの静的HTMLを書き出す。

出力:
  e/<講座id>/index.html        講座ページ
  topic/<テーマid>/index.html  テーマ別の一覧
  creator/<id>/index.html      クリエイター別の一覧
  lessons/index.html           全講座の一覧（静的ページの入口）
  sitemap.xml, robots.txt

デザインは index.html の <style> をそのまま流用するので、
index.html の見た目を変えたら、このスクリプトを実行し直すだけで反映される。

独自ドメインに移ったら BASE_URL だけ書き換える。
"""
import html
import json
import re
import shutil
from pathlib import Path

BASE_URL = "https://nyuuunyuu.github.io/eno-map/"

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
INDEX = (ROOT / "index.html").read_text(encoding="utf-8")
CSS = re.search(r"<style>(.*?)</style>", INDEX, re.S).group(1)
SITE = DATA["meta"]["title"]

TOPICS = {t["id"]: t for t in DATA["topics"]}
CREATORS = {c["id"]: c for c in DATA["creators"]}
ENTRIES = {e["id"]: e for e in DATA["entries"]}
LEVELS = DATA["levels"]

# テーマごとの色（index.html の図解の背景色と同じ）
TOPIC_BG = {
    "form": "#e4ff97", "perspective": "#c7f8fb", "value": "#e2e2e2", "edge": "#ffc9c1",
    "color": "#f2f2f2", "light": "#c4baff", "anatomy": "#ffc9c1", "render": "#c7f8fb",
    "tools": "#e4ff97", "design": "#e2e2e2",
}
AVC = ["#c4baff", "#e4ff97", "#ffc9c1", "#c7f8fb"]

EXTRA_CSS = """
.cover-s{border-radius:16px;height:160px;margin-bottom:32px;display:flex;align-items:flex-end;padding:20px 24px}
.cover-s span{font-family:var(--mono);font-size:12px;letter-spacing:.04em}
.mono-link{text-decoration:underline;text-underline-offset:3px}
"""


def esc(s):
    return html.escape(str(s or ""), quote=True)


def pad(n):
    return f"{n:02d}"


def desc_of(text, limit=110):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def page(path, title, description, body, crumbs, depth):
    """1ページ分のHTMLを組み立てる。depth は サイトのルートからの階層数。"""
    up = "../" * depth
    url = BASE_URL + path
    full_title = f"{title}｜{SITE}" if title != SITE else SITE
    bc = [{"@type": "ListItem", "position": i + 1, "name": n, "item": BASE_URL + p}
          for i, (n, p) in enumerate(crumbs)]
    ld = json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList",
                     "itemListElement": bc}, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{esc(SITE)}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(url)}">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">{ld}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300..700&family=Noto+Sans+JP:wght@300..700&family=JetBrains+Mono:wght@400&display=swap" rel="stylesheet">
<style>{CSS}{EXTRA_CSS}</style>
</head>
<body>
<header>
  <div class="wrap hbar">
    <a class="logo" href="{up}"><span class="mark"><i style="background:#000"></i><i style="background:#c4baff"></i><i style="background:#e4ff97"></i><i style="background:#ffc9c1"></i></span>{esc(SITE)}</a>
    <nav>
      <a href="{up}#route">学習ルート</a>
      <a href="{up}lessons/">テーマ辞典</a>
      <a href="{up}#creators">クリエイター</a>
    </nav>
    <div class="hright"><a class="pill" href="{up}#route">続きから</a></div>
  </div>
</header>
<main class="wrap">
{body}
</main>
<footer class="wrap">
  <p>{esc(DATA["meta"]["note"])}</p>
  <p>動画の権利は各クリエイターにあります。役に立った講座は、元の投稿で本人をフォローしてください。</p>
  <p class="anno" style="margin-top:16px">UPDATED {esc(DATA["meta"]["updated"])}</p>
</footer>
<script>
(function(){{
  var KEY='eno-map-done-v1', s={{}};
  try{{ s=JSON.parse(localStorage.getItem(KEY)||'{{}}'); }}catch(e){{}}
  document.querySelectorAll('[data-toggle]').forEach(function(b){{
    var id=b.dataset.toggle;
    function paint(){{ var d=!!s[id]; b.textContent=d?'学習済みを取り消す':'学習済みにする'; b.className=d?'ghost':'cta'; }}
    paint();
    b.addEventListener('click',function(){{ s[id]?delete s[id]:s[id]=1; try{{localStorage.setItem(KEY,JSON.stringify(s));}}catch(e){{}} paint(); }});
  }});
}})();
</script>
</body>
</html>
"""


def entry_card(e, up):
    t = TOPICS[e["topic"]]
    c = CREATORS.get(e["creator"], {})
    stats = f" · {esc(e['stats'])}" if e.get("stats") else ""
    return f"""<a class="gcard" href="{up}e/{e['id']}/">
    <div class="cover-s" style="background:{TOPIC_BG.get(e['topic'], '#f2f2f2')};height:120px;margin:0 0 8px"><span>{esc(t.get('en') or t['name'])}</span></div>
    <h3>{esc(e['title'])}</h3>
    <div class="by">{esc(c.get('name'))}{stats}</div>
    <div class="meta"><span class="tag">{esc(LEVELS[str(e['level'])])}</span><span class="tag">{esc(t['name'])}</span></div>
  </a>"""


def build_entry(e):
    t = TOPICS[e["topic"]]
    c = CREATORS.get(e["creator"], {})
    route = DATA["route"]
    si = next((i for i, s in enumerate(route) if e["id"] in s["entries"]), -1)
    nx = None
    if si >= 0:
        ids = route[si]["entries"]
        k = ids.index(e["id"])
        if k + 1 < len(ids):
            nx = ids[k + 1]
        elif si + 1 < len(route) and route[si + 1]["entries"]:
            nx = route[si + 1]["entries"][0]
    related = [x for x in DATA["entries"] if x["topic"] == e["topic"] and x["id"] != e["id"]][:6]
    links = [u for u in (e.get("url"), e.get("url2")) if u]

    points = "".join(f"<li><span>{pad(i + 1)}</span><div>{esc(p)}</div></li>"
                     for i, p in enumerate(e["points"]))
    link_html = "".join(
        f'<a href="{esc(u)}" target="_blank" rel="noopener">元の動画{" " + str(i + 1) if len(links) > 1 else ""}<span>↗</span></a>'
        for i, u in enumerate(links))
    link_html += "".join(
        f'<a href="{esc(x["url"])}" target="_blank" rel="noopener">{esc(x["name"])}<span>↗</span></a>'
        for x in e.get("tools") or [])
    if not links and c.get("url"):
        link_html += f'<a href="{esc(c["url"])}" target="_blank" rel="noopener">{esc(c["name"])}のアカウント（個別の投稿リンクは未収録）<span>↗</span></a>'
    rel_html = "".join(f'<a class="mini" href="../{x["id"]}/">{esc(x["title"])}</a>' for x in related) \
        or '<p class="note">まだありません</p>'
    step = f" / STEP {pad(si + 1)}" if si >= 0 else ""
    nx_html = f'<a class="ghost" href="../{nx}/">次：{esc(ENTRIES[nx]["title"])}</a>' if nx in ENTRIES else ""
    stats = f" · {esc(e['stats'])}" if e.get("stats") else ""

    body = f"""
  <div class="crumb anno"><a href="../../lessons/">TOPICS</a> / <a href="../../topic/{t['id']}/">{esc(t.get('en') or t['name'])}</a>{step}</div>
  <div class="detail">
    <article>
      <div class="cover-s" style="background:{TOPIC_BG.get(e['topic'], '#f2f2f2')}"><span>{esc(t.get('en') or t['name'])}</span></div>
      <div class="meta"><span class="tag">{esc(LEVELS[str(e['level'])])}</span><span class="tag">{esc(t['name'])}</span></div>
      <h1>{esc(e['title'])}</h1>
      <div class="by"><a class="mono-link" href="../../creator/{esc(c.get('id'))}/">{esc(c.get('name'))}</a>{stats} · {esc(e.get('platform'))}</div>
      <ol class="points">{points}</ol>
      <div class="practice">
        <div class="anno" style="color:#000">TODAY'S PRACTICE</div>
        <h3>今日の練習</h3>
        <p>{esc(e['practice'])}</p>
      </div>
      <div class="links">{link_html}</div>
      <div class="actions">
        <button class="cta" data-toggle="{esc(e['id'])}">学習済みにする</button>
        {nx_html}
      </div>
      <p class="note">要点はキャプションと動画の内容をもとにまとめたもので、発言をそのまま書き起こしたものではありません。練習課題はこのサイトで作ったものです。</p>
    </article>
    <aside class="aside">
      <h3>同じテーマの講座</h3>
      {rel_html}
      <div class="ad anno">AD SLOT</div>
    </aside>
  </div>"""
    description = desc_of(f"{e['title']}。" + "".join(x.rstrip("。") + "。" for x in e["points"]) + f"練習：{e['practice']}")
    crumbs = [(SITE, ""), (t["name"], f"topic/{t['id']}/"), (e["title"], f"e/{e['id']}/")]
    return page(f"e/{e['id']}/", e["title"], description, body, crumbs, 2)


def list_body(heading, lead, entries, up, side_active=None):
    side = f'<a href="{up}lessons/" class="{"on" if side_active is None else ""}">すべて <span class="anno">{len(DATA["entries"])}</span></a>'
    for x in DATA["topics"]:
        n = sum(1 for e in DATA["entries"] if e["topic"] == x["id"])
        on = "on" if side_active == x["id"] else ""
        side += f'<a href="{up}topic/{x["id"]}/" class="{on}">{esc(x["name"])} <span class="anno">{n}</span></a>'
    cards = "".join(entry_card(e, up) for e in entries) or '<div class="empty">まだ講座を収録していません。</div>'
    lead_html = f'<p class="lead">{esc(lead)}</p>' if lead else ""
    return f"""
  <div class="layout">
    <aside class="side">{side}</aside>
    <div>
      <div class="sec-h"><h2>{esc(heading)}</h2></div>
      {lead_html}
      <div class="egrid">{cards}</div>
    </div>
  </div>"""


def build_topic(t):
    entries = [e for e in DATA["entries"] if e["topic"] == t["id"]]
    body = list_body(t["name"], t["desc"], entries, "../../", t["id"])
    crumbs = [(SITE, ""), (t["name"], f"topic/{t['id']}/")]
    return page(f"topic/{t['id']}/", f"{t['name']}の講座一覧", desc_of(f"{t['name']}：{t['desc']}（{len(entries)}講座）"),
                body, crumbs, 2)


def build_creator(c, i):
    entries = [e for e in DATA["entries"] if e["creator"] == c["id"]]
    cards = "".join(entry_card(e, "../../") for e in entries) or '<div class="empty">まだ講座を収録していません。</div>'
    tags = f'<span class="tag">{esc(c.get("lang"))}</span>'
    if c.get("followers"):
        tags += f'<span class="tag">フォロワー {esc(c["followers"])}</span>'
    if c.get("style"):
        tags += f'<span class="tag">{esc(c["style"])}</span>'
    ig = f'<a class="ghost" href="{esc(c["url"])}" target="_blank" rel="noopener">{esc(c.get("platform") or "Instagram")}を開く ↗</a>' if c.get("url") else ""
    body = f"""
  <div class="crumb anno"><a href="../../#creators">CREATORS</a> / @{esc(c.get('handle'))}</div>
  <div class="av" style="background:{AVC[i % 4]};width:64px;height:64px;font-size:26px">{esc(c['name'][:1])}</div>
  <h1 style="font-size:clamp(32px,4.6vw,56px);font-weight:320;line-height:1.1;letter-spacing:-.015em;margin:20px 0 12px">{esc(c['name'])}</h1>
  <div class="meta">{tags}</div>
  <p class="lead" style="margin:24px 0">{esc(c.get('desc'))}</p>
  {ig}
  <section class="sec">
    <div class="sec-h"><h2>収録している講座</h2></div>
    <div class="egrid">{cards}</div>
  </section>"""
    crumbs = [(SITE, ""), (c["name"], f"creator/{c['id']}/")]
    return page(f"creator/{c['id']}/", f"{c['name']}の絵の講座", desc_of(f"{c['name']}：{c.get('desc', '')}"),
                body, crumbs, 2)


def build_lessons():
    body = list_body("テーマ辞典", "すべての講座をテーマ別に並べています。", DATA["entries"], "../")
    crumbs = [(SITE, ""), ("テーマ辞典", "lessons/")]
    return page("lessons/", "テーマ辞典（全講座）",
                f"絵のチュートリアル{len(DATA['entries'])}講座を、テーマ・レベル別に一覧で探せます。", body, crumbs, 1)


def write(rel, text):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def main():
    # 前回の生成物を消してから作り直す（data.json から消した講座のページが残らないように）
    for d in ("e", "topic", "creator", "lessons"):
        shutil.rmtree(ROOT / d, ignore_errors=True)

    urls = [""]
    write("lessons/index.html", build_lessons())
    urls.append("lessons/")
    for e in DATA["entries"]:
        write(f"e/{e['id']}/index.html", build_entry(e))
        urls.append(f"e/{e['id']}/")
    for t in DATA["topics"]:
        write(f"topic/{t['id']}/index.html", build_topic(t))
        urls.append(f"topic/{t['id']}/")
    for i, c in enumerate(DATA["creators"]):
        write(f"creator/{c['id']}/index.html", build_creator(c, i))
        urls.append(f"creator/{c['id']}/")

    lastmod = DATA["meta"]["updated"]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"  <url><loc>{esc(BASE_URL + u)}</loc><lastmod>{lastmod}</lastmod></url>" for u in urls]
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm) + "\n")
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {BASE_URL}sitemap.xml\n")

    print(f"built {len(urls)} pages "
          f"(講座 {len(DATA['entries'])} / テーマ {len(DATA['topics'])} / クリエイター {len(DATA['creators'])}) + sitemap.xml")


if __name__ == "__main__":
    main()
