import json, os, sys, urllib.request
from collections import Counter

USER = os.environ.get("GH_USER") or (sys.argv[1] if len(sys.argv) > 1 else None)
TOKEN = os.environ.get("GITHUB_TOKEN")
OUT_DIR = os.environ.get("OUT_DIR", "dist")

COLS, ROWS = 53, 7
CELL, GAP, PAD, TOP = 10, 3, 10, 22
MAX_GENS = 90
FRAME_S = 0.18
HOLD_FIRST_S, HOLD_LAST_S = 2.5, 1.5

THEMES = {
    "life.svg":      {"bg": "#ffffff", "empty": "#ebedf0", "text": "#57606a",
                      "lv": ["#9be9a8", "#40c463", "#30a14e", "#216e39"]},
    "life-dark.svg": {"bg": "#0d1117", "empty": "#161b22", "text": "#8b949e",
                      "lv": ["#0e4429", "#006d32", "#26a641", "#39d353"]},
}
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def fetch_grid(user, token):
    query = """query($login:String!){user(login:$login){contributionsCollection{
      contributionCalendar{weeks{contributionDays{weekday contributionLevel}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    grid = [[0] * COLS for _ in range(ROWS)]
    for c, week in enumerate(weeks[-COLS:]):
        for day in week["contributionDays"]:
            grid[day["weekday"]][c] = LEVELS[day["contributionLevel"]]
    return grid


def step(grid):
    new = [[0] * COLS for _ in range(ROWS)]
    for r in range(ROWS):
        for c in range(COLS):
            parents = [grid[(r + dr) % ROWS][(c + dc) % COLS]
                       for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
            parents = [p for p in parents if p]
            n = len(parents)
            if grid[r][c] and n in (2, 3):
                new[r][c] = grid[r][c]
            elif not grid[r][c] and n == 3:
                lv, count = Counter(parents).most_common(1)[0]
                if count == 1:
                    lv = next(x for x in (1, 2, 3, 4) if x not in parents)
                new[r][c] = lv
    return new


def simulate(seed):
    frames, seen = [seed], {}
    key = lambda g: tuple(tuple(bool(x) for x in row) for row in g)
    seen[key(seed)] = 0
    for _ in range(MAX_GENS):
        nxt = step(frames[-1])
        frames.append(nxt)
        k = key(nxt)
        if k in seen or not any(any(row) for row in nxt):
            break
        seen[k] = len(frames) - 1
    return frames


def render(frames, theme):
    W = PAD * 2 + COLS * (CELL + GAP) - GAP
    H = TOP + PAD + ROWS * (CELL + GAP) - GAP
    durs = [HOLD_FIRST_S] + [FRAME_S] * (len(frames) - 2) + [HOLD_LAST_S]
    total = sum(durs)
    xy = lambda r, c: (PAD + c * (CELL + GAP), TOP + r * (CELL + GAP))

    css, kf_names, out = [], {}, []
    css.append(f"text{{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;fill:{theme['text']}}}")
    css.append(".f{opacity:0;animation-timing-function:step-end;animation-iteration-count:infinite}")
    for d in sorted(set(durs)):
        name = f"k{len(kf_names)}"
        kf_names[d] = name
        pct = d / total * 100
        css.append(f"@keyframes {name}{{0%{{opacity:1}}{pct:.4f}%{{opacity:0}}100%{{opacity:0}}}}")

    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'viewBox="0 0 {W} {H}" width="{W}" height="{H}">')
    out.append(f"<style>{''.join(css)}</style><defs>")
    out.append(f'<rect id="e" width="{CELL}" height="{CELL}" rx="2" fill="{theme["empty"]}"/>')
    for i, col in enumerate(theme["lv"], 1):
        out.append(f'<rect id="l{i}" width="{CELL}" height="{CELL}" rx="2" fill="{col}"/>')
    out.append("</defs>")
    out.append(f'<rect width="{W}" height="{H}" rx="6" fill="{theme["bg"]}"/>')
    out.append('<text x="10" y="14">contributions × conway</text>')
    for r in range(ROWS):
        for c in range(COLS):
            x, y = xy(r, c)
            out.append(f'<use href="#e" xlink:href="#e" x="{x}" y="{y}"/>')

    t = 0.0
    for g, (grid, d) in enumerate(zip(frames, durs)):
        out.append(f'<g class="f" style="animation-name:{kf_names[d]};'
                   f'animation-duration:{total:.2f}s;animation-delay:{t:.2f}s">')
        label = "day 0: my actual commits" if g == 0 else f"generation {g}"
        out.append(f'<text x="{W - 10}" y="14" text-anchor="end">{label}</text>')
        for r in range(ROWS):
            for c in range(COLS):
                if grid[r][c]:
                    x, y = xy(r, c)
                    out.append(f'<use href="#l{grid[r][c]}" xlink:href="#l{grid[r][c]}" x="{x}" y="{y}"/>')
        out.append("</g>")
        t += d
    out.append("</svg>")
    return "".join(out)


def main():
    if not USER or not TOKEN:
        sys.exit("Set GH_USER and GITHUB_TOKEN")
    seed = fetch_grid(USER, TOKEN)
    frames = simulate(seed)
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, theme in THEMES.items():
        with open(os.path.join(OUT_DIR, name), "w") as f:
            f.write(render(frames, theme))
    print(f"{len(frames) - 1} generations written to {OUT_DIR}/")


if __name__ == "__main__":
    main()
