"""Tarjeta de actividad del perfil: el gráfico de contribuciones del último año con la
estética del header (rejilla, paleta cian/violeta/rosa) y una línea de escáner que lo revela.

Lee la página pública de contribuciones de GitHub, así que no necesita token.
Lo ejecuta cada día .github/workflows/activity.yml; para probarlo en local:
    python .github/scripts/activity.py --out ruta/activity.svg
"""
import argparse
import datetime as dt
import re
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

W, H = 1200, 440
CYAN, VIOLET, PINK = "#7CF7FF", "#A78BFA", "#F472B6"
BG, GRID, LINE = "#070c18", "#0e1828", "#16263b"
MONO = "'JetBrains Mono','Fira Code',Consolas,'DejaVu Sans Mono',monospace"
LEVELS = ["#111c2e", "#134e63", "#2bb3cc", VIOLET, PINK]  # 0 = sin contribuciones
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
SCAN_CYCLE, SCAN_PART = 7.0, 0.35  # el escáner barre durante el 35 % de cada ciclo de 7 s


def fetch(user):
    req = urllib.request.Request(f"https://github.com/users/{user}/contributions",
                                 headers={"User-Agent": "readme-activity-card"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf-8")
    counts = {}
    for m in re.finditer(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', html):
        n = re.match(r"\s*(\d[\d,]*) contributions? on", m.group(2))
        counts[m.group(1)] = int(n.group(1).replace(",", "")) if n else 0
    days = []
    for m in re.finditer(r"<td\b[^>]*\bdata-date=[^>]*>", html):
        tag = m.group(0)
        attr = lambda k: re.search(rf'\b{k}="([^"]*)"', tag).group(1)
        cid = attr("id")
        row, week = map(int, re.search(r"-(\d+)-(\d+)$", cid).groups())
        days.append({"date": dt.date.fromisoformat(attr("data-date")), "level": int(attr("data-level")),
                     "count": counts.get(cid, 0), "row": row, "week": week})
    days = [d for d in days if d["date"] <= dt.date.today()]  # GitHub va en UTC y puede incluir "mañana"
    if not days:
        raise SystemExit("No encontré el calendario de contribuciones (¿cambió la página de GitHub?)")
    return sorted(days, key=lambda d: d["date"])


def stats(days):
    total = sum(d["count"] for d in days)
    longest = run = 0
    for d in days:
        run = run + 1 if d["count"] else 0
        longest = max(longest, run)
    current = 0
    tail = days[:-1] if days[-1]["count"] == 0 else days  # si hoy aún no hay, la racha sigue viva
    for d in reversed(tail):
        if not d["count"]:
            break
        current += 1
    best = max(days, key=lambda d: (d["count"], d["date"]))
    return total, current, longest, best


def plural(n, one, many):
    return one if n == 1 else many


def render(days, user):
    total, current, longest, best = stats(days)
    weeks = max(d["week"] for d in days) + 1
    gx0, gx1, gy0 = 104, W - 60, 236
    pitch = (gx1 - gx0) / weeks
    cell = round(pitch * 0.78, 1)
    grid_h = pitch * 7

    # ── datos ──
    best_txt = f'el {best["date"].day} {MONTHS[best["date"].month - 1]}' if best["count"] else "aún ninguno"
    facts = [
        ("CONTRIBUCIONES", f"{total:,}".replace(",", "."), "en el último año"),
        ("RACHA ACTUAL", str(current), plural(current, "día", "días")),
        ("RACHA MÁXIMA", str(longest), plural(longest, "día", "días")),
        ("MEJOR DÍA", str(best["count"]), best_txt),
    ]
    colw = (W - 120) / len(facts)
    fact_svg = []
    for i, (label, value, unit) in enumerate(facts):
        x = 60 + i * colw
        fact_svg.append(
            f'<text x="{x:.0f}" y="112" font-size="12" letter-spacing="2.5" fill="#6b7a90">{escape(label)}</text>'
            f'<circle cx="{x + colw - 36:.0f}" cy="108" r="3" fill="{CYAN}" opacity="0.8"/>'
            f'<text x="{x:.0f}" y="156" fill="#e6edf3"><tspan font-size="34" font-weight="700">{escape(value)}</tspan>'
            f'<tspan dx="10" font-size="14" fill="#8b98ab">{escape(unit)}</tspan></text>'
        )

    # ── meses y días ──
    labels, last_week = [], -9
    for d in days:  # cada mes se rotula en la semana de su día 1, si no pisa al anterior
        if d["date"].day == 1 and d["week"] - last_week >= 3 and d["week"] < weeks - 1:
            last_week = d["week"]
            labels.append(f'<text x="{gx0 + d["week"] * pitch:.1f}" y="{gy0 - 12}" font-size="12" fill="#6b7a90">'
                          f'{MONTHS[d["date"].month - 1]}</text>')
    for row, name in ((1, "lun"), (3, "mié"), (5, "vie")):
        labels.append(f'<text x="60" y="{gy0 + row * pitch + cell * 0.8:.1f}" font-size="11" fill="#4f5d72">{name}</text>')

    # ── celdas ──
    cells = [f'<rect x="{gx0 + d["week"] * pitch:.1f}" y="{gy0 + d["row"] * pitch:.1f}" width="{cell}" height="{cell}" '
             f'rx="3" fill="{LEVELS[min(d["level"], 4)]}"/>' for d in days]
    today = days[-1]
    tx, ty = gx0 + today["week"] * pitch - 3, gy0 + today["row"] * pitch - 3

    # ── escáner: revela la rejilla una vez y luego vuelve a pasar cada pocos segundos ──
    sweep = SCAN_CYCLE * SCAN_PART
    span_x0, span_x1 = gx0 - 40, gx1 + 44  # al final del barrido la línea queda fuera de la rejilla
    scan_vals = f"{span_x0} 0;{span_x1} 0;{span_x1} 0"
    legend_x = W - 60 - 5 * 18 - 40
    legend = "".join(f'<rect x="{legend_x + i * 18}" y="{H - 52}" width="13" height="13" rx="3" fill="{c}"/>'
                     for i, c in enumerate(LEVELS))
    updated = dt.date.today().isoformat()
    title = (f"Actividad de {user}: {total} contribuciones en el último año, racha actual de {current} "
             f"{plural(current, 'día', 'días')}, racha máxima de {longest} {plural(longest, 'día', 'días')}.")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t">
  <title id="t">{escape(title)}</title>
  <!-- Generado por .github/scripts/activity.py: no edites este archivo -->
  <defs>
    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="{GRID}"/></pattern>
    <clipPath id="card"><rect x="2" y="2" width="{W-4}" height="{H-4}" rx="26"/></clipPath>
    <clipPath id="reveal"><rect x="0" y="0" height="{H}" width="0">
      <animate attributeName="width" from="{span_x0 + 4}" to="{span_x1 + 4}" begin="0s" dur="{sweep:.2f}s" fill="freeze"/>
    </rect></clipPath>
    <linearGradient id="scan" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset="0.85" stop-color="{CYAN}" stop-opacity="0.14"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0.9"/>
    </linearGradient>
  </defs>
  <g clip-path="url(#card)">
    <rect width="{W}" height="{H}" fill="{BG}"/>
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    <g font-family="{MONO}">
      <text x="60" y="62" font-size="12" letter-spacing="3" fill="#6b7a90">MINATO@DEV / ACTIVIDAD</text>
      <text x="{W-60}" y="62" font-size="13" text-anchor="end" fill="#8b98ab">@{escape(user)}</text>
      {"".join(fact_svg)}
      <path d="M60 188H{W-60}" stroke="{LINE}"/>
      {"".join(labels)}
      <g clip-path="url(#reveal)">
        {"".join(cells)}
        <rect x="{tx:.1f}" y="{ty:.1f}" width="{cell + 6}" height="{cell + 6}" rx="5" fill="none" stroke="{CYAN}" stroke-width="1.5">
          <animate attributeName="stroke-opacity" values="1;0.15;1" dur="1.6s" repeatCount="indefinite"/>
        </rect>
      </g>
      <rect x="-40" y="{gy0 - 8}" width="44" height="{grid_h + 10:.1f}" fill="url(#scan)">
        <animateTransform attributeName="transform" type="translate" values="{scan_vals}" keyTimes="0;{SCAN_PART};1" dur="{SCAN_CYCLE}s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="1;0" keyTimes="0;{SCAN_PART}" calcMode="discrete" dur="{SCAN_CYCLE}s" repeatCount="indefinite"/>
      </rect>
      <text x="60" y="{H - 42}" font-size="12" fill="#4f5d72">actualizado {updated}</text>
      <text x="{legend_x - 10}" y="{H - 42}" font-size="12" text-anchor="end" fill="#6b7a90">menos</text>
      {legend}
      <text x="{legend_x + 5 * 18 + 6}" y="{H - 42}" font-size="12" fill="#6b7a90">más</text>
    </g>
  </g>
  <rect x="2" y="2" width="{W-4}" height="{H-4}" rx="26" fill="none" stroke="#173a55"/>
</svg>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="LuisGonzalezMG")
    ap.add_argument("--out", default="dist/activity.svg")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(fetch(args.user), args.user), encoding="utf-8")
    print(f"escrito {out}")


if __name__ == "__main__":
    main()
