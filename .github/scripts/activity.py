"""Tarjeta de actividad del perfil: el año de contribuciones como una constelación en 7 anillos
(uno por día de la semana) alrededor de un núcleo con el total, y un cometa que recorre tus
mejores días en orden. Misma estética que el header: rejilla, paleta cian/violeta/rosa.

Lee la página pública de contribuciones de GitHub, así que no necesita token.
Lo ejecuta cada día .github/workflows/activity.yml; para probarlo en local:
    python .github/scripts/activity.py --out ruta/activity.svg
"""
import argparse
import datetime as dt
import math
import random
import re
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

W, H = 1200, 480
CYAN, VIOLET, PINK = "#7CF7FF", "#A78BFA", "#F472B6"
BG, GRID, LINE = "#070c18", "#0e1828", "#16263b"
MONO = "'JetBrains Mono','Fira Code',Consolas,'DejaVu Sans Mono',monospace"
LEVEL_COLOR = [None, "#2bb3cc", CYAN, VIOLET, PINK]
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
WEEKDAYS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"]

# geometría de la órbita
CX, CY = 330, 272
CORE_R, RING0, RING_STEP = 58, 84, 12.5
OUTER = RING0 + 6 * RING_STEP
# animación
REVEAL = 1.6                   # s que tarda la constelación en encenderse
COMET_BEGIN, COMET_TRAVEL, COMET_CYCLE = 1.2, 6.5, 9.5
COMET_STOPS = 24               # el cometa pasa por tus N mejores días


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
    active = sum(1 for d in days if d["count"])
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
    by_wd = [0] * 7
    for d in days:
        by_wd[d["row"]] += d["count"]
    wd = WEEKDAYS[by_wd.index(max(by_wd))]
    weekday = (wd if wd.endswith("s") else wd + "s") if total else ""
    return dict(total=total, active=active, longest=longest, current=current, best=best, weekday=weekday)


def plural(n, one, many):
    return one if n == 1 else many


def fmt(n):
    return f"{n:,}".replace(",", ".")


# ── geometría ────────────────────────────────────────────────────────────────
def position(d, n_days):
    """Cada día va en el anillo de su día de la semana, en el ángulo de su lugar en el año."""
    t = d["i"] / n_days
    a = math.radians(-90 + t * 360)
    r = RING0 + d["row"] * RING_STEP
    return CX + r * math.cos(a), CY + r * math.sin(a), t


def polar(r, t):
    a = math.radians(-90 + t * 360)
    return CX + r * math.cos(a), CY + r * math.sin(a)


def smooth_path(pts):
    """Curva Catmull-Rom convertida a Bézier cúbicas: el cometa pasa por todos los puntos sin picos."""
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}"
    return d


def spike(x, y, s):
    """Estrella de cuatro puntas para los días récord."""
    k = s * 0.22
    return (f"M{x:.1f} {y - s:.1f}L{x + k:.1f} {y - k:.1f}L{x + s:.1f} {y:.1f}L{x + k:.1f} {y + k:.1f}"
            f"L{x:.1f} {y + s:.1f}L{x - k:.1f} {y + k:.1f}L{x - s:.1f} {y:.1f}L{x - k:.1f} {y - k:.1f}Z")


# ── tarjeta ──────────────────────────────────────────────────────────────────
def render(days, user):
    for i, d in enumerate(days):
        d["i"] = i
    n = len(days)
    s = stats(days)
    rnd = random.Random(user)
    peak = max(d["count"] for d in days) or 1

    # fondo de estrellas que titilan (solo en la zona de la órbita)
    sky = []
    for _ in range(46):
        x, y = rnd.uniform(40, 610), rnd.uniform(84, H - 30)
        if math.hypot(x - CX, y - CY) < OUTER + 30:
            continue
        sky.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rnd.uniform(0.6, 1.3):.2f}" fill="#cfe8ff" opacity="0.1">'
                   f'<animate attributeName="opacity" values="0.08;0.55;0.08" dur="{rnd.uniform(4, 9):.1f}s" '
                   f'begin="-{rnd.uniform(0, 9):.1f}s" repeatCount="indefinite"/></circle>')

    # anillos guía, marcas de mes y etiquetas de los anillos
    guides = [f'<circle cx="{CX}" cy="{CY}" r="{RING0 + k * RING_STEP}" fill="none" stroke="{LINE}" stroke-opacity="0.55"/>'
              for k in range(7)]
    for d in days:
        if d["date"].day == 1:
            t = d["i"] / n
            (x1, y1), (x2, y2), (lx, ly) = polar(OUTER + 7, t), polar(OUTER + 13, t), polar(OUTER + 27, t)
            guides.append(f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="#2a3a52"/>'
                          f'<text x="{lx:.1f}" y="{ly + 4:.1f}" font-size="11" text-anchor="middle" fill="#6b7a90">'
                          f'{MONTHS[d["date"].month - 1]}</text>')

    # días: puntos apagados y estrellas que se encienden siguiendo el año
    top = {id(d) for d in sorted(days, key=lambda d: -d["count"])[:3] if d["count"]}
    dots, stars = [], []
    for d in days:
        x, y, t = position(d, n)
        if not d["count"]:
            dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.15" fill="#1f2d44"/>')
            continue
        c = LEVEL_COLOR[max(1, min(d["level"], 4))]
        r = 2.2 + 2.6 * math.sqrt(d["count"] / peak)
        begin = f'{0.3 + t * REVEAL:.2f}s'
        appear = f'<animate attributeName="opacity" from="0" to="1" begin="{begin}" dur="0.5s" fill="freeze"/>'
        if id(d) in top:
            stars.append(f'<g opacity="0">{appear}<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 5:.1f}" fill="{c}" opacity="0.22" filter="url(#blur)"/>'
                         f'<path d="{spike(x, y, r + 6)}" fill="#ffffff"/><circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 0.7:.1f}" fill="{c}"/></g>')
        else:
            stars.append(f'<g opacity="0">{appear}<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 2.5:.1f}" fill="{c}" opacity="0.3" filter="url(#blur)"/>'
                         f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{c}"/></g>')

    # cometa: entra desde fuera, recorre en orden tus mejores días y sale
    # Paradas: tus mejores días, pero como mucho uno cada ~11 días para que la órbita no zigzaguee.
    gap = max(1, round(n * 0.03))
    stops = []
    for d in sorted((d for d in days if d["count"]), key=lambda d: (-d["count"], d["i"])):
        if len(stops) < COMET_STOPS and all(abs(d["i"] - o["i"]) >= gap for o in stops):
            stops.append(d)
    stops.sort(key=lambda d: d["i"])
    comet = ""
    if stops:
        # Órbita de un año completo, siempre en sentido horario: el radio se interpola (en polares)
        # entre tus mejores días, así que pasa por cada uno sin retroceder ni hacer ganchos.
        keys = [(-0.04, OUTER + 46), *((d["i"] / n, RING0 + d["row"] * RING_STEP) for d in stops), (1.04, OUTER + 46)]
        pts, k = [], 0
        for j in range(181):
            t = -0.04 + 1.08 * j / 180
            while k < len(keys) - 2 and t > keys[k + 1][0]:
                k += 1
            (ta, ra), (tb, rb) = keys[k], keys[k + 1]
            u = 0 if tb == ta else min(max((t - ta) / (tb - ta), 0), 1)
            pts.append(polar(ra + (rb - ra) * (1 - math.cos(math.pi * u)) / 2, t))
        path = smooth_path(pts)
        kt = f"0;{COMET_TRAVEL / COMET_CYCLE:.3f};1"
        timing = f'begin="{COMET_BEGIN}s" dur="{COMET_CYCLE}s" repeatCount="indefinite"'
        trail = "".join(
            f'<path d="{path}" pathLength="1000" fill="none" stroke="{col}" stroke-width="{w}" stroke-opacity="{op}" '
            f'stroke-linecap="round" stroke-dasharray="{ln} 2000" stroke-dashoffset="{ln}">'
            f'<animate attributeName="stroke-dashoffset" values="{ln};{ln - 1000};{ln - 1000}" keyTimes="{kt}" {timing}/></path>'
            for col, w, op, ln in ((CYAN, 5, 0.12, 150), (CYAN, 2.6, 0.35, 90), ("#ffffff", 1.4, 0.85, 34)))
        fade = (f'<animate attributeName="opacity" values="0;1;1;0;0" '
                f'keyTimes="0;0.02;{COMET_TRAVEL / COMET_CYCLE - 0.03:.3f};{COMET_TRAVEL / COMET_CYCLE:.3f};1" {timing}/>')
        comet = (f'<g opacity="0">{fade}{trail}'
                 f'<g><animateMotion path="{path}" keyPoints="0;1;1" keyTimes="{kt}" calcMode="linear" {timing}/>'
                 f'<circle r="13" fill="url(#coma)"/><circle r="3.4" fill="#f2fffb"/></g></g>')

    # núcleo con el total
    core = (f'<circle cx="{CX}" cy="{CY}" r="{CORE_R + 16}" fill="url(#halo)"/>'
            f'<circle cx="{CX}" cy="{CY}" r="{CORE_R}" fill="{BG}" stroke="#14324a"/>'
            f'<circle cx="{CX}" cy="{CY}" r="{CORE_R}" fill="none" stroke="{CYAN}" stroke-opacity="0.55" stroke-width="1.5" '
            f'stroke-dasharray="70 140 30 125">'
            f'<animateTransform attributeName="transform" type="rotate" from="0 {CX} {CY}" to="360 {CX} {CY}" dur="40s" repeatCount="indefinite"/></circle>'
            f'<text x="{CX}" y="{CY + 6}" font-size="34" font-weight="700" text-anchor="middle" fill="#e6edf3">{fmt(s["total"])}</text>'
            f'<text x="{CX}" y="{CY + 26}" font-size="10" letter-spacing="1.5" text-anchor="middle" fill="#6b7a90">'
            f'{escape(plural(s["total"], "CONTRIBUCIÓN", "CONTRIBUCIONES"))}</text>')

    # panel de datos
    px0, px1 = 680, W - 60
    best = s["best"]
    best_unit = f'el {best["date"].day} {MONTHS[best["date"].month - 1]}' if best["count"] else "aún ninguno"
    facts = [
        ("DÍAS ACTIVOS", str(s["active"]), "en el último año"),
        ("RACHA ACTUAL", str(s["current"]), plural(s["current"], "día", "días")),
        ("RACHA MÁXIMA", str(s["longest"]), plural(s["longest"], "día", "días")),
        ("MEJOR DÍA", str(best["count"]), best_unit),
    ]
    colw = (px1 - px0) / 2
    panel = []
    for k, (label, value, unit) in enumerate(facts):
        x, y = px0 + (k % 2) * colw, 120 + (k // 2) * 84
        panel.append(
            f'<text x="{x:.0f}" y="{y}" font-size="12" letter-spacing="2.5" fill="#6b7a90">{escape(label)}</text>'
            f'<circle cx="{x + colw - 36:.0f}" cy="{y - 4}" r="3" fill="{CYAN}" opacity="0.8"/>'
            f'<text x="{x:.0f}" y="{y + 40}" fill="#e6edf3"><tspan font-size="32" font-weight="700">{escape(value)}</tspan>'
            f'<tspan dx="10" font-size="14" fill="#8b98ab">{escape(unit)}</tspan></text>')

    # volumen semanal
    weeks = max(d["week"] for d in days) + 1
    per_week = [0] * weeks
    for d in days:
        per_week[d["week"]] += d["count"]
    wmax = max(per_week) or 1
    hy0, hh = 410, 78
    pitch = (px1 - px0) / weeks
    bars = []
    for w, v in enumerate(per_week):
        h = max(2.0, hh * v / wmax) if v else 2.0
        fill = "url(#bar)" if v else "#1a2840"
        bars.append(f'<rect x="{px0 + w * pitch:.1f}" y="{hy0 - h:.1f}" width="{pitch * 0.62:.1f}" height="{h:.1f}" rx="1.5" fill="{fill}"/>')
    first, last = days[0]["date"], days[-1]["date"]
    panel.append(
        f'<text x="{px0}" y="{hy0 - hh - 22}" font-size="12" letter-spacing="2.5" fill="#6b7a90">VOLUMEN SEMANAL</text>'
        f'<text x="{px1}" y="{hy0 - hh - 22}" font-size="12" text-anchor="end" fill="#8b98ab">'
        f'{"más activo los " + escape(s["weekday"]) if s["weekday"] else ""}</text>'
        + "".join(bars) +
        f'<text x="{px0}" y="{hy0 + 20}" font-size="11" fill="#4f5d72">{MONTHS[first.month - 1]} {first.year}</text>'
        f'<text x="{px1}" y="{hy0 + 20}" font-size="11" text-anchor="end" fill="#4f5d72">{MONTHS[last.month - 1]} {last.year}</text>')

    title = (f"Actividad de {user} en el último año: {s['total']} contribuciones en {s['active']} días, "
             f"racha máxima de {s['longest']} {plural(s['longest'], 'día', 'días')}, "
             f"mejor día con {best['count']}. Cada día es un punto en un anillo por día de la semana.")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t">
  <title id="t">{escape(title)}</title>
  <!-- Generado por .github/scripts/activity.py: no edites este archivo -->
  <defs>
    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="{GRID}"/></pattern>
    <clipPath id="card"><rect x="2" y="2" width="{W-4}" height="{H-4}" rx="26"/></clipPath>
    <radialGradient id="halo"><stop offset="0.6" stop-color="#0d3550" stop-opacity="0.8"/><stop offset="1" stop-color="#0d3550" stop-opacity="0"/></radialGradient>
    <radialGradient id="coma"><stop offset="0" stop-color="#e8fbff" stop-opacity="0.95"/><stop offset="0.35" stop-color="{CYAN}" stop-opacity="0.55"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></radialGradient>
    <linearGradient id="bar" gradientUnits="userSpaceOnUse" x1="0" y1="{hy0}" x2="0" y2="{hy0 - hh}">
      <stop offset="0" stop-color="{CYAN}"/><stop offset="0.55" stop-color="{VIOLET}"/><stop offset="1" stop-color="{PINK}"/>
    </linearGradient>
    <filter id="blur" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="2.4"/></filter>
  </defs>
  <g clip-path="url(#card)">
    <rect width="{W}" height="{H}" fill="{BG}"/>
    <rect width="{W}" height="{H}" fill="url(#grid)"/>
    <g font-family="{MONO}">
      <text x="60" y="62" font-size="12" letter-spacing="3" fill="#6b7a90">MINATO@DEV / ACTIVIDAD</text>
      <text x="{W-60}" y="62" font-size="13" text-anchor="end" fill="#8b98ab">@{escape(user)}</text>
      {"".join(sky)}
      {"".join(guides)}
      {"".join(dots)}
      {core}
      {"".join(stars)}
      {comet}
      <path d="M{px0 - 40} 96V{H - 40}" stroke="{LINE}"/>
      {"".join(panel)}
      <text x="{px1}" y="{H - 30}" font-size="11" text-anchor="end" fill="#4f5d72">actualizado {dt.date.today().isoformat()}</text>
    </g>
  </g>
  <rect x="2" y="2" width="{W-4}" height="{H-4}" rx="26" fill="none" stroke="#173a55"/>
</svg>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="LuisGonzalezMG")
    ap.add_argument("--out", default="dist/activity.svg")
    ap.add_argument("--allow-empty", action="store_true", help="publicar aunque el año salga sin contribuciones")
    args = ap.parse_args()
    days = fetch(args.user)
    if not args.allow_empty and not any(d["count"] for d in days):
        # Un año entero en cero casi siempre significa que GitHub oculta la actividad a visitantes
        # (perfil privado). Fallar aquí evita sobrescribir la última tarjeta buena con ceros.
        raise SystemExit("GitHub muestra 0 contribuciones para visitantes: no publico la tarjeta. "
                         "Revisa Settings → Public profile → Contributions & activity.")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(days, args.user), encoding="utf-8")
    print(f"escrito {out}")


if __name__ == "__main__":
    main()
