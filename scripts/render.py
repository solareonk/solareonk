"""Buat kartu SVG profil dari config.json dan GitHub API. Hanya butuh Python standar."""
import hashlib, json, os, re, urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config.json").read_text())
TODAY = datetime.now(timezone(timedelta(hours=CFG["timezone_offset_hours"]))).date()
W = 860
THEMES = {
    "dark": dict(bg="#0d1117", line="#30363d", text="#e6edf3", dim="#7d8590", accent="#ffffff", bar="#8b949e", art="#e6edf3"),
    "light": dict(bg="#ffffff", line="#d1d9e0", text="#1f2328", dim="#59636e", accent="#000000", bar="#8c959f", art="#1f2328"),
}
QUERY = """query($login:String!){user(login:$login){createdAt followers{totalCount}
 repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){totalCount nodes{stargazerCount}}
 contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""

def fetch():
    token = os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request("https://api.github.com/graphql",
        json.dumps({"query": QUERY, "variables": {"login": CFG["username"]}}).encode(),
        {"Authorization": f"Bearer {token}", "User-Agent": "profile-card"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise SystemExit(data["errors"])
    return data["data"]["user"]

def uptime(start):
    months = (TODAY.year - start.year) * 12 + TODAY.month - start.month - (TODAY.day < start.day)
    y, m = divmod(months, 12)
    return f"{y} year{'s' * (y != 1)}, {m} month{'s' * (m != 1)}"

def text(x, y, s, fill, size=13, anchor="start", weight=400, width=None):
    fit = f' textLength="{width:.1f}" lengthAdjust="spacingAndGlyphs"' if width else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" xml:space="preserve"{fit}>{escape(str(s))}</text>')

def wrap(h, t, label, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" '
            f'aria-label="{escape(label)}"><rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{t["bg"]}" '
            f'stroke="{t["line"]}"/><g font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace">'
            f'{"".join(body)}</g></svg>\n')

def card(u, theme):
    t, h = THEMES[theme], 384
    art = (ROOT / f"assets/portrait_{theme}.txt").read_text().rstrip("\n").split("\n")
    cw, lh = 3.5, 7.0
    top = (h - len(art) * lh) / 2 + 5.5
    out = [text(38, top + i * lh, l, t["art"], 5.8, width=len(l) * cw) for i, l in enumerate(art) if l.strip()]
    out.append(f'<circle cx="213" cy="{h / 2}" r="179" fill="none" stroke="{t["line"]}"/>')
    x0, x1, y = 428, W - 26, 54

    def heading(s):
        out.append(text(x0, y, s, t["accent"], 14, weight=700, width=len(s) * 8.4))
        out.append(f'<path d="M{x0 + len(s) * 8.4 + 10:.1f} {y - 4}H{x1}" stroke="{t["line"]}"/>')

    def row(k, v):
        kw, vw = len(k) * 7.8, len(v) * 7.8
        out.append(text(x0, y, k, t["dim"], width=kw))
        out.append(f'<path d="M{x0 + kw + 8:.1f} {y - 3}H{x1 - vw - 8:.1f}" stroke="{t["line"]}" stroke-dasharray="1.5 5"/>')
        out.append(text(x1, y, v, t["text"], anchor="end", width=vw))

    repos = u["repositories"]
    sections = [
        (f'{CFG["username"]}@github', CFG["info"]),
        ("contact", CFG["contact"]),
        ("stats", [["Public repos", repos["totalCount"]],
                   ["Stars", sum(r["stargazerCount"] for r in repos["nodes"])],
                   ["Followers", u["followers"]["totalCount"]],
                   ["Contributions (1y)", f'{u["contributionsCollection"]["contributionCalendar"]["totalContributions"]:,}']]),
    ]
    up = uptime(date.fromisoformat(u["createdAt"][:10]))
    for title, rows in sections:
        heading(title); y += 24
        for k, v in rows:
            row(k, str(v).replace("{uptime}", up)); y += 22
        y += 13
    return wrap(h, t, f'{CFG["username"]}: GitHub profile card', out)

def graph(u, theme):
    t, h = THEMES[theme], 300
    days = {date.fromisoformat(d["date"]): d["contributionCount"]
            for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    first = TODAY.replace(day=1)
    length = ((first + timedelta(days=32)).replace(day=1) - first).days
    month = [days.get(first + timedelta(days=i), 0) for i in range(length)]
    passed = month[:TODAY.day]
    best = max(range(len(passed)), key=passed.__getitem__)
    # Hari ini yang masih kosong tidak memutus streak.
    d = TODAY if days.get(TODAY) else TODAY - timedelta(days=1)
    streak = 0
    while days.get(d):
        streak += 1; d -= timedelta(days=1)
    out = [text(26, 36, "contributions", t["accent"], 14, weight=700),
           text(W - 26, 36, TODAY.strftime("%B %Y"), t["dim"], 12, "end")]
    for i, (v, l) in enumerate([(f"{sum(passed):,}", "this month"), (f"{passed[best]:,}", f"best day ({first:%b} {best + 1})"),
                                (f"{sum(passed) / len(passed):.1f}", "daily average"), (sum(map(bool, passed)), "active days"),
                                (f"{streak}d", "current streak")]):
        x = 26 + i * 166
        out += [text(x, 78, v, t["text"], 22, weight=600), text(x, 97, l, t["dim"], 11)]
    base, full, step, peak = 262, 130, (W - 52) / length, max(month) or 1
    out.append(f'<path d="M26 {base + .5}H{W - 26}" stroke="{t["line"]}"/>')
    for i, n in enumerate(month):
        x = 26 + i * step
        if n:
            bh = max(3, n / peak * full)
            fill = t["accent"] if i == best else t["bar"]
            out.append(f'<rect x="{x + 3:.1f}" y="{base - bh:.1f}" width="{step - 6:.1f}" height="{bh:.1f}" rx="2" fill="{fill}"/>')
        if i + 1 in (1, 5, 10, 15, 20, 25, length) or i + 1 == TODAY.day:
            now = i + 1 == TODAY.day
            if now or abs(i + 1 - TODAY.day) > 1:
                out.append(text(x + step / 2, base + 20, i + 1, t["accent"] if now else t["dim"], 11, "middle", 700 if now else 400))
    return wrap(h, t, f"{sum(passed)} contributions in {TODAY:%B %Y}", out)

if __name__ == "__main__":
    user = fetch()
    readme = (ROOT / "README.md").read_text()
    for theme in THEMES:
        for kind, draw in (("card", card), ("graph", graph)):
            svg = draw(user, theme)
            # Nama file ikut isi. GitHub membuang ?v= saat redirect, jadi hanya
            # nama baru yang membuat browser mengambil gambar baru.
            name = f"{kind}_{theme}-{hashlib.sha256(svg.encode()).hexdigest()[:8]}.svg"
            for old in ROOT.glob(f"{kind}_{theme}*.svg"):
                old.unlink()
            (ROOT / name).write_text(svg)
            readme = re.sub(rf"{kind}_{theme}[-\w]*\.svg(\?v=\w+)?", name, readme)
    (ROOT / "README.md").write_text(readme)
