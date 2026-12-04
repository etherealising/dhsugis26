# -*- coding: utf-8 -*-
"""
Jooniste generaator (SVG formaadis) eesti keele korpuse dokmeta.txt andmestiku
vanuse, tekstitüübi ja keeletaseme seoste illustreerimiseks.

Kõik 8 joonist genereeritakse otse `dokmeta.txt` andmetest, liikudes
lihtsamatest kirjeldavatest jaotustest keerukamate mitmemõõtmeliste
ja vähema selgusega seosteni (jääkide maatriks, alatasemete profiil,
Simpsoni paradoks, kolmikkoosmõju žanriti, multinoomne regressioon).
"""

from __future__ import annotations

import collections
import csv
import html
import math
import os
import sys
from typing import Dict, List, Sequence, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import analyze_vanus_tekstityyp_keeletase as stats  # noqa: E402

DATA_PATH = os.path.join(SCRIPT_DIR, "dokmeta.txt")
OUT_DIR = os.path.join(SCRIPT_DIR, "joonised")

FONT = "Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"

COL_A = "#e08e0b"      # algtase A (soe merevaik)
COL_B = "#2563eb"      # kesktase B (sinine)
COL_C = "#059669"      # kõrgtase C (roheline)
COL_NA = "#cbd5e1"     # puuduv
COL_INK = "#0f172a"
COL_MUTED = "#475569"
COL_LIGHT = "#94a3b8"
COL_GRID = "#e2e8f0"
COL_BG = "#ffffff"
COL_PANEL = "#f8fafc"

AGE_ORDER = ["kuni18", "kuni26", "kuni40", "41plus"]
AGE_SHORT = {
    "kuni18": "kuni 18 a",
    "kuni26": "19–26 a (kuni26)",
    "kuni40": "27–40 a (kuni40)",
    "41plus": "41+ a",
}
AGE_TINY = {
    "kuni18": "≤18",
    "kuni26": "19–26",
    "kuni40": "27–40",
    "41plus": "41+",
}
BROAD_ORDER = ["A", "B", "C"]
RAW_LEVEL_ORDER = ["A", "A1", "A2", "B", "B1", "B2", "C", "C1", "C2"]
CEFR6_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def svg_header(w: int, h: int) -> List[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="{COL_BG}"/>',
    ]


def svg_footer(parts: List[str]) -> str:
    parts.append("</svg>")
    return "\n".join(parts)


def text_el(
    x: float,
    y: float,
    txt: object,
    size: int = 13,
    weight: str = "normal",
    fill: str = COL_INK,
    anchor: str = "start",
    extra: str = "",
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" {extra}>{esc(txt)}</text>'
    )


def title_block(parts: List[str], w: int, title: str, subtitle: str, y0: float = 36) -> None:
    parts.append(text_el(32, y0, title, size=21, weight="700", fill=COL_INK))
    parts.append(text_el(32, y0 + 24, subtitle, size=13, fill=COL_MUTED))
    parts.append(f'<line x1="32" y1="{y0+36:.1f}" x2="{w-32}" y2="{y0+36:.1f}" stroke="{COL_GRID}" stroke-width="1"/>')


def footer_note(parts: List[str], w: int, h: int, note: str) -> None:
    parts.append(f'<line x1="32" y1="{h-34}" x2="{w-32}" y2="{h-34}" stroke="{COL_GRID}" stroke-width="1"/>')
    parts.append(text_el(32, h - 14, note, size=11, fill=COL_MUTED))


def save_svg(filename: str, content: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def is_ok(v: str | None) -> bool:
    return v is not None and v != "" and v != "NA"


def lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> str:
    t = max(0.0, min(1.0, t))
    r = round(c1[0] + (c2[0] - c1[0]) * t)
    g = round(c1[1] + (c2[1] - c1[1]) * t)
    b = round(c1[2] + (c2[2] - c1[2]) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


# ============================================================================
# JOONIS 1: Põhitunnuste jaotus ja puuduvad andmed (lihtne ülevaade)
# ============================================================================
def chart_01_distributions(rows: List[dict]) -> str:
    w, h = 1280, 620
    p = svg_header(w, h)
    n_tot = len(rows)
    n_v = sum(is_ok(r["vanus"]) for r in rows)
    n_t = sum(is_ok(r["tekstityyp"]) for r in rows)
    n_k = sum(is_ok(r["keeletase"]) for r in rows)

    title_block(
        p, w,
        "1. Põhitunnuste jaotus ja andmete katvus (dokmeta.txt)",
        f"Kogumaht N = {n_tot:,}".replace(",", " ") +
        f" dokumenti | Kehtivad väärtused: vanus {n_v} ({100*n_v/n_tot:.1f}%), "
        f"tekstitüüp {n_t} ({100*n_t/n_tot:.1f}%), keeletase {n_k} ({100*n_k/n_tot:.1f}%)",
    )

    # 3 paneeli: vasak (vanus), keskmine (tekstityyp), parem (keeletase)
    panels = [
        (32, 92, 360, 470, f"A. Vanuserühmad (kehtiv N = {n_v})", f"Puudub (NA/tühi): {n_tot-n_v} ({100*(n_tot-n_v)/n_tot:.1f}%)"),
        (416, 92, 430, 470, f"B. Tekstitüüp (kehtiv N = {n_t})", f"Puudub (NA/tühi): {n_tot-n_t} ({100*(n_tot-n_t)/n_tot:.1f}%)"),
        (870, 92, 378, 470, f"C. Keeletase toorkoodina (kehtiv N = {n_k})", f"Puudub (NA/tühi): {n_tot-n_k} ({100*(n_tot-n_k)/n_tot:.1f}%)"),
    ]
    for x0, y0, pw, ph, ptitle, psub in panels:
        p.append(f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" rx="8" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
        p.append(text_el(x0 + 16, y0 + 26, ptitle, size=14, weight="700", fill=COL_INK))
        p.append(text_el(x0 + 16, y0 + 44, psub, size=11.5, fill=COL_MUTED))

    # Paneel A: Vanus (vertikaalsed tulbad)
    v_cnts = collections.Counter(r["vanus"] for r in rows if is_ok(r["vanus"]))
    ax0, ay0, aw, ah = 32 + 48, 92 + 78, 360 - 70, 470 - 130
    max_v = max(v_cnts.values())
    bar_w = 50
    step_x = aw / len(AGE_ORDER)
    age_cols = ["#0ea5e9", "#6366f1", "#f59e0b", "#ef4444"]
    for idx, ag in enumerate(AGE_ORDER):
        cnt = v_cnts[ag]
        bh = (cnt / max_v) * (ah - 20)
        bx = ax0 + idx * step_x + (step_x - bar_w) / 2
        by = ay0 + ah - bh
        p.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh:.1f}" rx="4" fill="{age_cols[idx]}"/>')
        p.append(text_el(bx + bar_w / 2, by - 16, f"{cnt}", size=12, weight="700", anchor="middle"))
        p.append(text_el(bx + bar_w / 2, by - 3, f"({100*cnt/n_v:.1f}%)", size=10.5, fill=COL_MUTED, anchor="middle"))
        p.append(text_el(bx + bar_w / 2, ay0 + ah + 18, AGE_TINY[ag], size=12, weight="600", anchor="middle"))
        p.append(text_el(bx + bar_w / 2, ay0 + ah + 33, ag, size=10, fill=COL_MUTED, anchor="middle"))
    p.append(f'<line x1="{ax0}" y1="{ay0+ah}" x2="{ax0+aw}" y2="{ay0+ah}" stroke="{COL_LIGHT}"/>')

    # Paneel B: Tekstitüüp (horisontaalsed tulbad, kõik 13 tüüpi)
    t_cnts = collections.Counter(r["tekstityyp"] for r in rows if is_ok(r["tekstityyp"]))
    t_items = t_cnts.most_common()
    bx0, by0, bw, bh_tot = 416 + 115, 92 + 64, 430 - 195, 470 - 80
    max_t = t_items[0][1]
    row_h = bh_tot / len(t_items)
    for idx, (tg, cnt) in enumerate(t_items):
        y = by0 + idx * row_h + 3
        b_len = max(2.0, (cnt / max_t) * bw)
        p.append(text_el(bx0 - 8, y + row_h * 0.56, tg, size=11.5, weight="600" if cnt >= 100 else "normal", anchor="end"))
        p.append(f'<rect x="{bx0}" y="{y:.1f}" width="{b_len:.1f}" height="{row_h-7:.1f}" rx="3" fill="#3b82f6"/>')
        p.append(text_el(bx0 + b_len + 6, y + row_h * 0.56, f"{cnt} ({100*cnt/n_t:.1f}%)", size=10.5, fill=COL_MUTED))

    # Paneel C: Keeletase (9 taset A..C2, värvitud ülemkogumi A/B/C järgi)
    k_cnts = collections.Counter(r["keeletase"] for r in rows if is_ok(r["keeletase"]))
    cx0, cy0, cw, ch_tot = 870 + 62, 92 + 64, 378 - 145, 470 - 110
    max_k = max(k_cnts.values())
    row_hk = ch_tot / len(RAW_LEVEL_ORDER)
    lvl_col = {"A": COL_A, "B": COL_B, "C": COL_C}
    for idx, lv in enumerate(RAW_LEVEL_ORDER):
        cnt = k_cnts.get(lv, 0)
        y = cy0 + idx * row_hk + 4
        b_len = max(2.0, (cnt / max_k) * cw) if cnt > 0 else 0
        col = lvl_col[lv[0]]
        is_broad = len(lv) == 1
        op = "1.0" if is_broad else "0.68"
        p.append(text_el(cx0 - 10, y + row_hk * 0.58, lv, size=12, weight="700" if is_broad else "600", fill=col, anchor="end"))
        p.append(f'<rect x="{cx0}" y="{y:.1f}" width="{b_len:.1f}" height="{row_hk-8:.1f}" rx="3" fill="{col}" fill-opacity="{op}"/>')
        p.append(text_el(cx0 + b_len + 6, y + row_hk * 0.58, f"{cnt} ({100*cnt/n_k:.1f}%)", size=10.5, fill=COL_MUTED))

    # Legend paneelis C
    ly = 92 + 432
    p.append(f'<rect x="886" y="{ly}" width="12" height="12" rx="2" fill="{COL_A}"/>')
    p.append(text_el(903, ly + 10, "A-tasemed", size=11, fill=COL_MUTED))
    p.append(f'<rect x="980" y="{ly}" width="12" height="12" rx="2" fill="{COL_B}"/>')
    p.append(text_el(997, ly + 10, "B-tasemed", size=11, fill=COL_MUTED))
    p.append(f'<rect x="1074" y="{ly}" width="12" height="12" rx="2" fill="{COL_C}"/>')
    p.append(text_el(1091, ly + 10, "C-tasemed (heledam = alatase)", size=11, fill=COL_MUTED))

    footer_note(p, w, h, "Allikas: dokmeta.txt (N = 12 724). Paneelis C on koos nii üldkategooriad (A, B, C; 71.1% kehtivatest) kui alatasemed (A1–C2; 28.9%).")
    return save_svg("01_tunnuste_jaotus_ja_puuduvad.svg", svg_footer(p))


# ============================================================================
# JOONIS 2: Vanus x Keeletase (lihtne 100% virnastatud ülevaade koguvalimis)
# ============================================================================
def chart_02_age_vs_level_simple(rows: List[dict]) -> str:
    w, h = 1040, 560
    p = svg_header(w, h)
    vk = [r for r in rows if is_ok(r["vanus"]) and is_ok(r["keeletase"])]
    mat = stats.contingency_table(vk, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
    st = stats.chi2_and_assoc(mat)

    title_block(
        p, w,
        "2. Keeletasemete jaotus vanusegruppide lõikes (kogu paarikaupa valim)",
        f"N = {st['n']} | Pearson chi^2 = {st['chi2']:.1f} (df = 6, p < 1e-15), Craméri V_corr = {st['cramer_v_corr']:.3f}",
    )

    # Legend
    lx0, ly0 = 180, 92
    for idx, (lbl, col) in enumerate([("Algtase (A / A1 / A2)", COL_A), ("Kesktase (B / B1 / B2)", COL_B), ("Kõrgtase (C / C1 / C2)", COL_C)]):
        lx = lx0 + idx * 240
        p.append(f'<rect x="{lx}" y="{ly0}" width="14" height="14" rx="3" fill="{col}"/>')
        p.append(text_el(lx + 20, ly0 + 12, lbl, size=12.5, weight="600"))

    x0, y0, pw, ph = 180, 128, 720, 320
    # X telje skaala 0..100%
    for pct in [0, 25, 50, 75, 100]:
        gx = x0 + (pct / 100.0) * pw
        p.append(f'<line x1="{gx:.1f}" y1="{y0}" x2="{gx:.1f}" y2="{y0+ph}" stroke="{COL_GRID}" stroke-dasharray="3,3"/>')
        p.append(text_el(gx, y0 + ph + 20, f"{pct}%", size=11.5, fill=COL_MUTED, anchor="middle"))

    row_h = ph / len(AGE_ORDER)
    cols = [COL_A, COL_B, COL_C]
    for i, ag in enumerate(AGE_ORDER):
        rs = st["row_sums"][i]
        ry = y0 + i * row_h + 14
        bh = row_h - 28
        p.append(text_el(x0 - 14, ry + bh / 2 - 2, AGE_SHORT[ag], size=13, weight="700", anchor="end"))
        p.append(text_el(x0 - 14, ry + bh / 2 + 14, f"n = {rs}", size=11.5, fill=COL_MUTED, anchor="end"))

        cx = x0
        for j in range(3):
            cnt = mat[i][j]
            frac = cnt / rs
            seg_w = frac * pw
            p.append(f'<rect x="{cx:.1f}" y="{ry:.1f}" width="{seg_w:.1f}" height="{bh:.1f}" fill="{cols[j]}" stroke="#ffffff" stroke-width="1.5"/>')
            if frac >= 0.08:
                p.append(text_el(cx + seg_w / 2, ry + bh / 2 + 4, f"{100*frac:.1f}% ({cnt})", size=12, weight="700", fill="#ffffff", anchor="middle"))
            cx += seg_w

    # Esiletõstmise kast 41plus C-taseme anomaalia kohta
    p.append(f'<rect x="640" y="{y0 + 3*row_h + 6:.1f}" width="266" height="{row_h-12:.1f}" rx="4" fill="none" stroke="#991b1b" stroke-width="2" stroke-dasharray="4,3"/>')
    p.append(text_el(915, y0 + 3 * row_h + row_h / 2 - 4, "Tähelepanu: 57.1% C!", size=12, weight="700", fill="#991b1b"))
    p.append(text_el(915, y0 + 3 * row_h + row_h / 2 + 13, "(132 / 137 on C2)", size=11, fill="#991b1b"))

    footer_note(
        p, w, h,
        "Märkus: koguvalimis on 41+ vanuserühmas näiline kõrgtaseme (C) ülekaal, mida selgitab joonis 6 (korpuse `cYDRkpymb` mõju).",
    )
    return save_svg("02_vanus_ja_keeletase_koond.svg", svg_footer(p))


# ============================================================================
# JOONIS 3: Tekstitüüp x Keeletase (järjestatud horisontaalne tulpdiagramm)
# ============================================================================
def chart_03_genre_vs_level(rows: List[dict]) -> str:
    w, h = 1140, 680
    p = svg_header(w, h)
    tk = [r for r in rows if is_ok(r["tekstityyp"]) and is_ok(r["keeletase"])]
    genres = sorted(set(r["tekstityyp"] for r in tk))
    mat_raw = stats.contingency_table(tk, "tekstityyp", "keeletase", genres, BROAD_ORDER, lambda s: s[0])
    st_raw = stats.chi2_and_assoc(mat_raw)
    kw_raw = stats.kruskal_wallis_from_table(mat_raw)

    # Järjesta keskmise astaku (C-taseme suunas) järgi kahanevalt
    order_idx = sorted(range(len(genres)), key=lambda i: kw_raw["group_mean_ranks"][i], reverse=True)
    genres_sorted = [genres[i] for i in order_idx]
    mat = [mat_raw[i] for i in order_idx]

    title_block(
        p, w,
        "3. Keeletasemete jaotus tekstitüüpide lõikes (tugevaim seos andmestikus)",
        f"N = {st_raw['n']} | chi^2 = {st_raw['chi2']:.1f} (df = 22, p < 1e-15), "
        f"Craméri V_corr = {st_raw['cramer_v_corr']:.3f}, Kruskal-Wallise epsilon^2 = {kw_raw['epsilon2']:.3f}, Theili U(K|T) = {100*st_raw['u_y_given_x']:.1f}%",
    )

    lx0, ly0 = 165, 90
    for idx, (lbl, col) in enumerate([("Algtase (A)", COL_A), ("Kesktase (B)", COL_B), ("Kõrgtase (C)", COL_C)]):
        lx = lx0 + idx * 170
        p.append(f'<rect x="{lx}" y="{ly0}" width="14" height="14" rx="3" fill="{col}"/>')
        p.append(text_el(lx + 20, ly0 + 12, lbl, size=12.5, weight="600"))

    x0, y0, pw, ph = 165, 122, 680, 470
    for pct in [0, 25, 50, 75, 100]:
        gx = x0 + (pct / 100.0) * pw
        p.append(f'<line x1="{gx:.1f}" y1="{y0}" x2="{gx:.1f}" y2="{y0+ph}" stroke="{COL_GRID}" stroke-dasharray="3,3"/>')
        p.append(text_el(gx, y0 + ph + 18, f"{pct}%", size=11, fill=COL_MUTED, anchor="middle"))

    # Kõrval minitulpdiagramm valimimahu n jaoks
    nx0, nw = 885, 200
    p.append(text_el(nx0, y0 - 8, "Tekstide arv (n)", size=12, weight="700", fill=COL_MUTED))
    max_n = max(sum(row) for row in mat)

    row_h = ph / len(genres_sorted)
    cols = [COL_A, COL_B, COL_C]
    for i, g in enumerate(genres_sorted):
        rs = sum(mat[i])
        ry = y0 + i * row_h + 4
        bh = row_h - 8
        p.append(text_el(x0 - 12, ry + bh / 2 + 4, g, size=12.5, weight="700" if rs >= 100 else "600", anchor="end"))

        cx = x0
        for j in range(3):
            cnt = mat[i][j]
            frac = cnt / rs
            seg_w = frac * pw
            if seg_w > 0:
                p.append(f'<rect x="{cx:.1f}" y="{ry:.1f}" width="{seg_w:.1f}" height="{bh:.1f}" fill="{cols[j]}" stroke="#ffffff" stroke-width="1"/>')
            if frac >= 0.11:
                p.append(text_el(cx + seg_w / 2, ry + bh / 2 + 4, f"{100*frac:.0f}%", size=11, weight="700", fill="#ffffff", anchor="middle"))
            cx += seg_w

        # Maht paremal
        n_bar = max(2.0, (rs / max_n) * (nw - 55))
        p.append(f'<rect x="{nx0}" y="{ry+4:.1f}" width="{n_bar:.1f}" height="{bh-8:.1f}" rx="3" fill="#64748b"/>')
        p.append(text_el(nx0 + n_bar + 6, ry + bh / 2 + 4, f"{rs}", size=11.5, weight="600", fill=COL_INK))

    footer_note(p, w, h, "Järjestatud keeletaseme keskmise astaku järgi ülevalt alla. `arvamuslugu` (n=182) on 100% C-tasemel; `isikiri` ja `harjutus` on >77% A-tasemel.")
    return save_svg("03_tekstityyp_ja_keeletase.svg", svg_footer(p))


# ============================================================================
# JOONIS 4: Vanus x Tekstitüüp (Habermani standardiseeritud jääkide maatriks)
# ============================================================================
def chart_04_age_genre_residuals(rows: List[dict]) -> str:
    w, h = 1140, 690
    p = svg_header(w, h)
    vt = [r for r in rows if is_ok(r["vanus"]) and is_ok(r["tekstityyp"])]
    g_cnt = collections.Counter(r["tekstityyp"] for r in vt)
    genres = [g for g, _ in g_cnt.most_common()]
    mat = stats.contingency_table(vt, "vanus", "tekstityyp", AGE_ORDER, genres)
    st = stats.chi2_and_assoc(mat)

    title_block(
        p, w,
        "4. Vanuse ja tekstitüübi peidetud seosed: standardiseeritud jääkide soojuskaart (z_ij)",
        f"N = {st['n']} | chi^2 = {st['chi2']:.1f} (df = {st['df']}, p < 1e-15), Craméri V_corr = {st['cramer_v_corr']:.3f} | Punane = oodatust sagedam, sinine = harvem",
    )

    # Veerud = vanus (4), read = tekstitüübid (12)
    x0, y0, cw, ch = 220, 145, 195, 38
    for i, ag in enumerate(AGE_ORDER):
        cx = x0 + i * cw + cw / 2
        p.append(text_el(cx, y0 - 22, AGE_SHORT[ag], size=13, weight="700", anchor="middle"))
        p.append(text_el(cx, y0 - 7, f"(n = {st['row_sums'][i]})", size=11, fill=COL_MUTED, anchor="middle"))

    c_blue = (29, 78, 216)
    c_white = (248, 250, 252)
    c_red = (220, 38, 38)

    for j, g in enumerate(genres):
        ry = y0 + j * ch
        p.append(text_el(x0 - 12, ry + ch / 2 + 4, f"{g} (n={st['col_sums'][j]})", size=12, weight="700" if st["col_sums"][j] >= 100 else "600", anchor="end"))
        for i in range(len(AGE_ORDER)):
            z = st["adj_res"][i][j]
            obs = mat[i][j]
            pct = 100.0 * obs / st["row_sums"][i]
            # Värvi intensiivsus küllastub |z| = 10 juures (et 37.7 ei peseks teisi välja)
            t = min(1.0, abs(z) / 10.0)
            fill = lerp_color(c_white, c_red if z >= 0 else c_blue, t)
            txt_col = "#ffffff" if t > 0.55 else COL_INK
            stars = "***" if abs(z) > 3.89 else ("**" if abs(z) > 3.29 else ("*" if abs(z) > 1.96 else ""))
            cx = x0 + i * cw
            p.append(f'<rect x="{cx:.1f}" y="{ry:.1f}" width="{cw-2:.1f}" height="{ch-2:.1f}" rx="4" fill="{fill}" stroke="#e2e8f0"/>')
            p.append(text_el(cx + cw / 2, ry + ch / 2 - 1, f"z = {z:+.1f} {stars}", size=11.5, weight="700", fill=txt_col, anchor="middle"))
            p.append(text_el(cx + cw / 2, ry + ch / 2 + 13, f"n={obs} ({pct:.1f}%)", size=10, fill=txt_col if t > 0.55 else COL_MUTED, anchor="middle"))

    # Värvilegend paremal
    lx0, ly0 = 1025, 165
    p.append(text_el(lx0, ly0 - 12, "Jääk z_ij", size=12, weight="700"))
    steps = 40
    bar_h = 260
    for s in range(steps):
        frac = 1.0 - 2.0 * s / (steps - 1)  # +1 kuni -1
        col = lerp_color(c_white, c_red if frac >= 0 else c_blue, abs(frac))
        p.append(f'<rect x="{lx0}" y="{ly0 + s*(bar_h/steps):.1f}" width="22" height="{bar_h/steps + 1:.1f}" fill="{col}"/>')
    p.append(f'<rect x="{lx0}" y="{ly0}" width="22" height="{bar_h}" fill="none" stroke="{COL_LIGHT}"/>')
    p.append(text_el(lx0 + 28, ly0 + 10, "≥ +10 (väga üle)", size=11, fill=COL_MUTED))
    p.append(text_el(lx0 + 28, ly0 + bar_h / 2 + 4, "0 (oodatav)", size=11, fill=COL_MUTED))
    p.append(text_el(lx0 + 28, ly0 + bar_h, "≤ −10 (väga ala)", size=11, fill=COL_MUTED))

    footer_note(p, w, h, "Habermani kohandatud jäägid z_ij mõõdavad kõrvalekallet sõltumatuse eeldusest. * |z|>1.96, ** |z|>3.29 (p<0.001), *** |z|>3.89 (p<0.0001). Värviskaala piir |z|=10.")
    return save_svg("04_vanus_ja_tekstityyp_jaakide_maatriks.svg", svg_footer(p))


# ============================================================================
# JOONIS 5: Peidetud kodeeringuerinevus: üldtasemed vs alatasemed A1..C2
# ============================================================================
def chart_05_sublevels_coding(rows: List[dict]) -> str:
    w, h = 1180, 580
    p = svg_header(w, h)
    vk_sub = [r for r in rows if is_ok(r["vanus"]) and r["keeletase"] in CEFR6_ORDER]
    tk_sub = [r for r in rows if is_ok(r["tekstityyp"]) and r["keeletase"] in CEFR6_ORDER]

    mat_vk = stats.contingency_table(vk_sub, "vanus", "keeletase", AGE_ORDER, CEFR6_ORDER)
    ord_vk = stats.ordinal_stats(mat_vk, n_perm=2000, seed=42)

    title_block(
        p, w,
        "5. Vähem ilmselge eripära: täpsete CEFR-alatasemete (A1–C2) koondumine",
        f"Alatasemega märgendatud tekstid vanusega (N = {len(vk_sub)}): Spearmani rho = {ord_vk['spearman_rho']:+.3f} (p < 0.001) — tugevamalt kallutatud kui üldtasemed!",
    )

    sub_cols = {
        "A1": "#fbbf24", "A2": "#d97706",
        "B1": "#60a5fa", "B2": "#1d4ed8",
        "C1": "#34d399", "C2": "#047857",
    }

    # Legend
    lx0, ly0 = 64, 92
    for idx, lv in enumerate(CEFR6_ORDER):
        lx = lx0 + idx * 100
        p.append(f'<rect x="{lx}" y="{ly0}" width="14" height="14" rx="3" fill="{sub_cols[lv]}"/>')
        p.append(text_el(lx + 20, ly0 + 12, lv, size=12.5, weight="700"))

    # Paneel A: Vanus x A1..C2
    n41_sub = sum(mat_vk[3])
    c2_41_sub = mat_vk[3][5]
    p.append(f'<rect x="32" y="122" width="545" height="398" rx="8" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
    p.append(text_el(50, 148, f"A. Alatasemed vanusegruppides (N = {len(vk_sub)})", size=14, weight="700"))
    p.append(text_el(50, 166, f"A1 esineb vaid 1 korral; 41+ grupis on {c2_41_sub}/{n41_sub} ({100*c2_41_sub/n41_sub:.1f}%) tasemel C2", size=11.5, fill=COL_MUTED))

    x0, y0, pw, ph = 155, 190, 395, 290
    row_h = ph / len(AGE_ORDER)
    for i, ag in enumerate(AGE_ORDER):
        rs = sum(mat_vk[i])
        ry = y0 + i * row_h + 10
        bh = row_h - 20
        p.append(text_el(x0 - 10, ry + bh / 2 - 2, AGE_TINY[ag], size=12.5, weight="700", anchor="end"))
        p.append(text_el(x0 - 10, ry + bh / 2 + 13, f"n={rs}", size=11, fill=COL_MUTED, anchor="end"))
        cx = x0
        for j, lv in enumerate(CEFR6_ORDER):
            cnt = mat_vk[i][j]
            frac = cnt / rs if rs else 0
            sw = frac * pw
            if sw > 0:
                p.append(f'<rect x="{cx:.1f}" y="{ry:.1f}" width="{sw:.1f}" height="{bh:.1f}" fill="{sub_cols[lv]}" stroke="#ffffff" stroke-width="1"/>')
            if frac >= 0.12:
                p.append(text_el(cx + sw / 2, ry + bh / 2 + 4, f"{lv} {100*frac:.0f}%", size=10.5, weight="700", fill="#ffffff", anchor="middle"))
            cx += sw

    # Paneel B: Top tekstitüübid alatasemetes (n >= 15)
    p.append(f'<rect x="598" y="122" width="550" height="398" rx="8" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
    g_cnt = collections.Counter(r["tekstityyp"] for r in tk_sub)
    top_g = [g for g, c in g_cnt.most_common() if c >= 15]
    mat_tk = stats.contingency_table(tk_sub, "tekstityyp", "keeletase", top_g, CEFR6_ORDER)
    p.append(text_el(616, 148, f"B. Alatasemed peamistes tekstitüüpides (n ≥ 15)", size=14, weight="700"))
    p.append(text_el(616, 166, "Ülejäänud 71.1% andmestikust on märgendatud vaid üldtasemena (A, B, C)", size=11.5, fill=COL_MUTED))

    bx0, by0, bpw, bph = 720, 190, 405, 300
    row_hb = bph / len(top_g)
    for i, g in enumerate(top_g):
        rs = sum(mat_tk[i])
        ry = by0 + i * row_hb + 5
        bh = row_hb - 10
        p.append(text_el(bx0 - 10, ry + bh / 2 + 4, f"{g} ({rs})", size=11.5, weight="700", anchor="end"))
        cx = bx0
        for j, lv in enumerate(CEFR6_ORDER):
            cnt = mat_tk[i][j]
            frac = cnt / rs if rs else 0
            sw = frac * bpw
            if sw > 0:
                p.append(f'<rect x="{cx:.1f}" y="{ry:.1f}" width="{sw:.1f}" height="{bh:.1f}" fill="{sub_cols[lv]}" stroke="#ffffff" stroke-width="1"/>')
            if frac >= 0.14:
                p.append(text_el(cx + sw / 2, ry + bh / 2 + 4, f"{lv} {100*frac:.0f}%", size=10, weight="700", fill="#ffffff", anchor="middle"))
            cx += sw

    footer_note(p, w, h, "Näitab, et täpsed alatasemed ei ole žanriti ühtlaselt jaotunud: nt `essee` kasutab peamiselt B1/B2/A2, `harjutus` B1/A2/B2 ja `arvamuslugu` ainult C2.")
    return save_svg("05_alatasemed_A1_C2_profiil.svg", svg_footer(p))


# ============================================================================
# JOONIS 6: Simpsoni paradoks (koguvalim vs õppijad ilma cYDRkpymb-ta)
# ============================================================================
def chart_06_simpsons_paradox(rows: List[dict]) -> str:
    w, h = 1180, 620
    p = svg_header(w, h)
    vk_all = [r for r in rows if is_ok(r["vanus"]) and is_ok(r["keeletase"])]
    vk_learn = [r for r in vk_all if r["korpus"] != "cYDRkpymb"]

    mat_all = stats.contingency_table(vk_all, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
    mat_learn = stats.contingency_table(vk_learn, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
    ord_all = stats.ordinal_stats(mat_all, n_perm=2000, seed=42)
    ord_learn = stats.ordinal_stats(mat_learn, n_perm=2000, seed=42)

    title_block(
        p, w,
        "6. Simpsoni paradoks: kuidas alamkorpus `cYDRkpymb` pöörab vanuse–keeletaseme seose ümber",
        "Koguvalimis näib vanus keeletasemega peaaegu sõltumatu (C-tase hüppab 41+ rühmas), kuid õppijate seas on seos selgelt NEGATIIVNE",
    )

    panels = [
        (32, 96, 546, 468, f"A. Koguvalim (N = {len(vk_all)})",
         f"Spearmani rho = {ord_all['spearman_rho']:+.4f} (p = {ord_all['p_perm']:.3f}) | Sisaldab `cYDRkpymb` (181 teksti)", mat_all, True),
        (602, 96, 546, 468, f"B. Ainult õppijad (ilma `cYDRkpymb`-ta, N = {len(vk_learn)})",
         f"Spearmani rho = {ord_learn['spearman_rho']:+.4f} (p = {ord_learn['p_perm']:.4f}) | Puhas õppijate trend", mat_learn, False),
    ]

    for x0, y0, pw, ph, ptitle, psub, mat, highlight in panels:
        p.append(f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" rx="8" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
        p.append(text_el(x0 + 18, y0 + 28, ptitle, size=14.5, weight="700"))
        p.append(text_el(x0 + 18, y0 + 48, psub, size=11.5, fill="#b91c1c" if not highlight else COL_MUTED, weight="600" if not highlight else "normal"))

        gx0, gy0, gw, gh = x0 + 58, y0 + 96, pw - 90, 290
        for pct in [0, 25, 50, 75, 100]:
            yy = gy0 + gh - (pct / 100.0) * gh
            p.append(f'<line x1="{gx0}" y1="{yy:.1f}" x2="{gx0+gw}" y2="{yy:.1f}" stroke="{COL_GRID}"/>')
            p.append(text_el(gx0 - 8, yy + 4, f"{pct}%", size=11, fill=COL_MUTED, anchor="end"))

        xs = [gx0 + (i + 0.5) * (gw / 4.0) for i in range(4)]
        for i, ag in enumerate(AGE_ORDER):
            rs = sum(mat[i])
            p.append(text_el(xs[i], gy0 + gh + 22, AGE_TINY[ag], size=12.5, weight="700", anchor="middle"))
            p.append(text_el(xs[i], gy0 + gh + 38, f"n={rs}", size=11, fill=COL_MUTED, anchor="middle"))

        # Jooned A, B, C osakaaludele
        series = [
            (0, "Algtase A", COL_A),
            (1, "Kesktase B", COL_B),
            (2, "Kõrgtase C", COL_C),
        ]
        for j, lbl, col in series:
            pts = []
            for i in range(4):
                rs = sum(mat[i])
                pct = 100.0 * mat[i][j] / rs
                yy = gy0 + gh - (pct / 100.0) * gh
                pts.append((xs[i], yy, pct))
            d_str = " ".join(f"{'M' if k==0 else 'L'} {pt[0]:.1f},{pt[1]:.1f}" for k, pt in enumerate(pts))
            p.append(f'<path d="{d_str}" fill="none" stroke="{col}" stroke-width="3"/>')
            for idx_p, (px, py, pct) in enumerate(pts):
                p.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{col}" stroke="#ffffff" stroke-width="1.5"/>')
                # Nutikas nihutus, et sildid ei kattuks
                if highlight:
                    if j == 0:
                        dy = 16 if idx_p in (0, 1) else -10
                    elif j == 1:
                        dy = -10 if idx_p in (0, 1) else 17
                    else:
                        dy = -10 if idx_p == 3 else 17
                else:
                    if j == 0:
                        dy = 16 if idx_p in (0, 1) else -10
                    elif j == 1:
                        dy = -10 if idx_p in (0, 1) else 16
                    else:
                        dy = 17
                p.append(text_el(px, py + dy, f"{pct:.1f}%", size=11, weight="700", fill=col, anchor="middle"))

        # Legend paneeli sees
        for j, lbl, col in series:
            lx = x0 + 24 + j * 155
            ly = y0 + 68
            p.append(f'<line x1="{lx}" y1="{ly}" x2="{lx+18}" y2="{ly}" stroke="{col}" stroke-width="3"/>')
            p.append(text_el(lx + 24, ly + 4, lbl, size=11.5, weight="600", fill=col))

        if highlight:
            # Nooleke 41plus C-taseme tipu juurde
            px, py = xs[3], gy0 + gh - (100.0 * mat[3][2] / sum(mat[3])) / 100.0 * gh
            p.append(text_el(px - 10, py - 24, "↑ `cYDRkpymb` mõju (emakeel='eesti')", size=10.5, weight="700", fill="#991b1b", anchor="end"))

    footer_note(p, w, h, "Simpsoni paradoks: alamkorpuses `cYDRkpymb` kirjutavad peamiselt 41+ ja 27–40 a emakeelsed autorid C2-arvamuslugusid; õppijate seas algtaseme osakaal vanusega kasvab (34.2% -> 62.0%).")
    return save_svg("06_simpsoni_paradoks_korpus.svg", svg_footer(p))


# ============================================================================
# JOONIS 7: Kolmikkoosmõju [VTK] väikeste paneelidena (small multiples)
# ============================================================================
def chart_07_threeway_by_genre(rows: List[dict]) -> str:
    w, h = 1240, 760
    p = svg_header(w, h)
    vtk = [r for r in rows if is_ok(r["vanus"]) and is_ok(r["tekstityyp"]) and is_ok(r["keeletase"])]

    genres_to_show = [
        ("essee", "Negatiivne trend"),
        ("vastkys", "Mittemonotoonne (tipp 19–26)"),
        ("muu", "Nõrk / ebaühtlane"),
        ("isikiri", "Negatiivne trend"),
        ("harjutus", "Nõrk positiivne trend"),
        ("amtkiri", "Tugev negatiivne trend"),
        ("tolge", "Negatiivne suund"),
        ("analyys", "Positiivne suund (väike N)"),
        ("ymberjutustus", "Tugev negatiivne trend"),
    ]

    title_block(
        p, w,
        "7. Kolmikkoosmõju [vanus × tekstitüüp × keeletase]: seos vanusega eri žanrite sees",
        "Log-lineaarne kolmikinteraktsioon G^2 = 206.1 (p < 1e-15): vanuse mõju keeletasemele ei ole kõigis tekstitüüpides ühesugune (täielik valim, N = 3 634)",
    )

    # Legend
    for idx, (lbl, col) in enumerate([("A-tase (%)", COL_A), ("B-tase (%)", COL_B), ("C-tase (%)", COL_C)]):
        lx = 32 + idx * 145
        p.append(f'<rect x="{lx}" y="86" width="12" height="12" rx="2" fill="{col}"/>')
        p.append(text_el(lx + 18, 96, lbl, size=12, weight="600"))

    cols_n = 3
    pw, ph = 382, 192
    gap_x, gap_y = 15, 16
    x_start, y_start = 32, 112

    for idx, (g, tag) in enumerate(genres_to_show):
        r_idx = idx // cols_n
        c_idx = idx % cols_n
        x0 = x_start + c_idx * (pw + gap_x)
        y0 = y_start + r_idx * (ph + gap_y)

        sub = [r for r in vtk if r["tekstityyp"] == g]
        m = stats.contingency_table(sub, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
        ords = stats.ordinal_stats(m, n_perm=1000, seed=42)
        kw = stats.kruskal_wallis_from_table(m)

        p.append(f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" rx="7" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
        p.append(text_el(x0 + 12, y0 + 22, f"{g} (N = {len(sub)})", size=13.5, weight="700"))
        rho_col = "#b91c1c" if ords["spearman_rho"] < -0.1 else ("#047857" if ords["spearman_rho"] > 0.1 else "#1d4ed8")
        p.append(text_el(x0 + pw - 12, y0 + 22, f"rho = {ords['spearman_rho']:+.2f} | H = {kw['H']:.1f}", size=11.5, weight="700", fill=rho_col, anchor="end"))
        p.append(text_el(x0 + 12, y0 + 38, f"{tag} (perm. p = {stats.format_p(ords['p_perm'])})", size=10.5, fill=COL_MUTED))

        gx0, gy0, gw, gh = x0 + 40, y0 + 52, pw - 62, 108
        for pct in [0, 50, 100]:
            yy = gy0 + gh - (pct / 100.0) * gh
            p.append(f'<line x1="{gx0}" y1="{yy:.1f}" x2="{gx0+gw}" y2="{yy:.1f}" stroke="{COL_GRID}"/>')
            p.append(text_el(gx0 - 6, yy + 3, f"{pct}%", size=9.5, fill=COL_MUTED, anchor="end"))

        bar_slot = gw / 4.0
        bw = 36
        for i, ag in enumerate(AGE_ORDER):
            rs = sum(m[i])
            bx = gx0 + i * bar_slot + (bar_slot - bw) / 2
            p.append(text_el(bx + bw / 2, gy0 + gh + 14, AGE_TINY[ag], size=10, weight="600", anchor="middle"))
            p.append(text_el(bx + bw / 2, gy0 + gh + 25, f"n={rs}", size=9, fill=COL_MUTED, anchor="middle"))
            if rs == 0:
                p.append(text_el(bx + bw / 2, gy0 + gh / 2, "—", size=12, fill=COL_LIGHT, anchor="middle"))
                continue
            cy = gy0 + gh
            for j, col in [(0, COL_A), (1, COL_B), (2, COL_C)]:
                bh = (m[i][j] / rs) * gh
                if bh > 0:
                    cy -= bh
                    p.append(f'<rect x="{bx:.1f}" y="{cy:.1f}" width="{bw}" height="{bh:.1f}" fill="{col}" stroke="#ffffff" stroke-width="0.7"/>')

    footer_note(p, w, h, "Märkus: `arvamuslugu` (100% C2) ja `referaat` (ainult `kuni26`) jäeti paneelidest välja. Paneel `vastkys` selgitab, miks rho ~ 0 on eksitav: 19–26 a tipnevad C-tasemel (36.5%), 27+ langevad A-tasemele.")
    return save_svg("07_kolmikkoosmoju_zanri_kaupa.svg", svg_footer(p))


# ============================================================================
# JOONIS 8: Multinoomse logistilise regressiooni efektid (Forest Plot + R^2)
# ============================================================================
def chart_08_multinomial_effects(rows: List[dict]) -> str:
    w, h = 1220, 680
    p = svg_header(w, h)
    vtk = [r for r in rows if is_ok(r["vanus"]) and is_ok(r["tekstityyp"]) and is_ok(r["keeletase"])]
    learners = [r for r in vtk if r["korpus"] != "cYDRkpymb"]

    reg_genres_keep = ["essee", "vastkys", "muu", "isikiri", "harjutus", "amtkiri", "tolge", "analyys"]
    reg_genre_levels = reg_genres_keep + ["muu_vaike"]

    def build_design(subset, use_age, use_genre):
        age_dummies = ["kuni18", "kuni40", "41plus"]
        genre_dummies = [g for g in reg_genre_levels if g != "essee"]
        names = ["(Intercept)"]
        if use_age:
            names.extend([f"vanus={a}" for a in age_dummies])
        if use_genre:
            names.extend([f"tüüp={g}" for g in genre_dummies])
        grouped: Dict[Tuple[int, ...], List[int]] = {}
        k_map = {"A": 0, "B": 1, "C": 2}
        for r in subset:
            v = r["vanus"]
            g = r["tekstityyp"] if r["tekstityyp"] in reg_genres_keep else "muu_vaike"
            x = [1.0]
            if use_age:
                x.extend([1.0 if v == a else 0.0 for a in age_dummies])
            if use_genre:
                x.extend([1.0 if g == gd else 0.0 for gd in genre_dummies])
            key = tuple(int(val) for val in x)
            grouped.setdefault(key, [0, 0, 0])[k_map[r["keeletase"][0]]] += 1
        return [([float(k_el) for k_el in key], cnts) for key, cnts in grouped.items()], names

    d_null, _ = build_design(learners, False, False)
    d_age, _ = build_design(learners, True, False)
    d_gen, _ = build_design(learners, False, True)
    d_full, fnames = build_design(learners, True, True)

    m_null = stats.fit_multinomial_logit(d_null)
    m_age = stats.fit_multinomial_logit(d_age)
    m_gen = stats.fit_multinomial_logit(d_gen)
    m_full = stats.fit_multinomial_logit(d_full)

    r2_age = 1.0 - m_age["ll"] / m_null["ll"]
    r2_gen = 1.0 - m_gen["ll"] / m_null["ll"]
    r2_full = 1.0 - m_full["ll"] / m_null["ll"]

    title_block(
        p, w,
        "8. Multinoomne logistiline regressioon (õppijad, N = 3 453): sõltumatud šansside suhted (OR)",
        f"Baasklassid: keeletase='A', vanus='kuni26', tekstityyp='essee' | Kogu mudeli LRT chi^2 = {2*(m_full['ll']-m_null['ll']):.1f} (p < 1e-15), McFaddeni R^2 = {r2_full:.4f}",
    )

    # Vasak paneel: Forest plot log2/log10 skaalal (OR 0.02 .. 300)
    p.append(f'<rect x="32" y="94" width="790" height="534" rx="8" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
    p.append(text_el(50, 120, "A. Šansside suhted (OR ja 95% CI, log-skaala) võrreldes A-tasemega", size=14, weight="700"))

    # Legend
    p.append(f'<circle cx="56" cy="142" r="5" fill="{COL_B}"/>')
    p.append(text_el(68, 146, "B vs A (baas)", size=12, weight="600", fill=COL_B))
    p.append(f'<circle cx="190" cy="142" r="5" fill="{COL_C}"/>')
    p.append(text_el(202, 146, "C vs A (baas)", size=12, weight="600", fill=COL_C))
    p.append(text_el(340, 146, "OR > 1: suurem tõenäosus olla kõrgemal tasemel", size=11.5, fill=COL_MUTED))

    fx0, fy0, fw, fh = 195, 166, 595, 415
    log_min, log_max = math.log10(0.02), math.log10(300.0)

    def x_of_or(val: float) -> float:
        lv = max(log_min, min(log_max, math.log10(max(1e-6, val))))
        return fx0 + ((lv - log_min) / (log_max - log_min)) * fw

    for tick in [0.05, 0.1, 0.25, 1, 4, 10, 50, 200]:
        tx = x_of_or(tick)
        is_one = tick == 1
        p.append(f'<line x1="{tx:.1f}" y1="{fy0}" x2="{tx:.1f}" y2="{fy0+fh}" stroke="{"#475569" if is_one else COL_GRID}" stroke-width="{"1.6" if is_one else "1"}" {"stroke-dasharray=\"4,3\"" if is_one else ""}/>')
        p.append(text_el(tx, fy0 + fh + 18, f"{tick}", size=10.5, weight="700" if is_one else "normal", fill=COL_INK if is_one else COL_MUTED, anchor="middle"))
    p.append(text_el(fx0 + fw / 2, fy0 + fh + 36, "Šansside suhe OR (log-skaala; 1 = puudub erinevus baaskategooriast)", size=11.5, fill=COL_MUTED, anchor="middle"))

    p_dim = len(fnames)
    feats_plot = list(range(1, p_dim))  # ilma interceptita
    row_hf = fh / len(feats_plot)
    for idx_r, j in enumerate(feats_plot):
        fname = fnames[j]
        ry = fy0 + idx_r * row_hf
        if j == 4:  # eraldaja vanuse ja tekstitüübi vahel
            p.append(f'<line x1="48" y1="{ry:.1f}" x2="{fx0+fw}" y2="{ry:.1f}" stroke="{COL_LIGHT}" stroke-dasharray="3,3"/>')
        p.append(text_el(fx0 - 12, ry + row_hf / 2 + 4, fname, size=12, weight="700", anchor="end"))

        for cls_idx, dy_off, col in [(0, -6, COL_B), (1, +6, COL_C)]:
            b = m_full["beta"][cls_idx * p_dim + j]
            se = m_full["se"][cls_idx * p_dim + j]
            or_v = math.exp(b)
            lo = math.exp(b - 1.96 * se)
            hi = math.exp(b + 1.96 * se)
            yy = ry + row_hf / 2 + dy_off
            x_lo = x_of_or(lo)
            x_hi = x_of_or(hi)
            x_mid = x_of_or(or_v)
            p.append(f'<line x1="{x_lo:.1f}" y1="{yy:.1f}" x2="{x_hi:.1f}" y2="{yy:.1f}" stroke="{col}" stroke-width="2"/>')
            p.append(f'<circle cx="{x_mid:.1f}" cy="{yy:.1f}" r="4.2" fill="{col}"/>')

    # Parem paneel: Mudelite seletusjõud (McFaddeni pseudo-R^2 ja LRT Delta chi^2)
    rx0, ry0, rw, rh = 842, 94, 346, 534
    p.append(f'<rect x="{rx0}" y="{ry0}" width="{rw}" height="{rh}" rx="8" fill="{COL_PANEL}" stroke="{COL_GRID}"/>')
    p.append(text_el(rx0 + 18, ry0 + 28, "B. Kumb tunnus selgitab rohkem?", size=14, weight="700"))
    p.append(text_el(rx0 + 18, ry0 + 48, "Mudelite võrdlus (McFaddeni pseudo-R^2)", size=12, fill=COL_MUTED))

    bars = [
        ("Ainult `vanus`", r2_age, "#f59e0b", f"Delta chi^2 = {2*(m_full['ll']-m_gen['ll']):.1f} (lisaks tüübile)"),
        ("Ainult `tekstityyp`", r2_gen, "#2563eb", f"Delta chi^2 = {2*(m_full['ll']-m_age['ll']):.1f} (lisaks vanusele)"),
        ("Mõlemad koos", r2_full, "#059669", f"Nagelkerke R^2 = {(1 - math.exp((2/m_full['n'])*(m_null['ll']-m_full['ll']))) / (1 - math.exp((2/m_full['n'])*m_null['ll'])):.3f}"),
    ]
    bx0, by0, bw = rx0 + 24, ry0 + 92, rw - 48
    max_r2 = 0.14
    for idx_b, (lbl, val, col, sub) in enumerate(bars):
        yy = by0 + idx_b * 96
        p.append(text_el(bx0, yy, lbl, size=13, weight="700"))
        p.append(text_el(bx0 + bw, yy, f"R^2 = {val:.4f}", size=13, weight="700", fill=col, anchor="end"))
        p.append(f'<rect x="{bx0}" y="{yy+10}" width="{bw}" height="24" rx="4" fill="#e2e8f0"/>')
        b_len = (val / max_r2) * bw
        p.append(f'<rect x="{bx0}" y="{yy+10}" width="{b_len:.1f}" height="24" rx="4" fill="{col}"/>')
        p.append(text_el(bx0, yy + 50, sub, size=11, fill=COL_MUTED))

    # Põhijärelduste kast all paremal
    p.append(f'<rect x="{rx0+18}" y="{ry0+374}" width="{rw-36}" height="140" rx="6" fill="#ffffff" stroke="{COL_GRID}"/>')
    p.append(text_el(rx0 + 30, ry0 + 398, "Põhijäreldused mudelist:", size=12.5, weight="700"))
    notes = [
        "1. Tekstitüüp selgitab ~4.6x rohkem kui vanus.",
        "2. `kuni18` omab suuremaid šansse olla B/C",
        "   tasemel kui `kuni26` (OR = 1.62 ja 2.20).",
        "3. `kuni40` on selgelt madalamal tasemel",
        "   (OR = 0.52 ja 0.42, p < 0.0001).",
        "4. `analyys` ja `vastkys` seostuvad tugevalt",
        "   kõrgtasemega; `isikiri`/`harjutus` A-ga.",
    ]
    for k, ln in enumerate(notes):
        p.append(text_el(rx0 + 30, ry0 + 418 + k * 14.5, ln, size=11, fill=COL_MUTED))

    footer_note(p, w, h, "Õppijate alamvalim (ilma `cYDRkpymb`-ta). Harvad žanrid (`referaat`, `ymberjutustus`, `batoo`) koondatud gruppi `muu_vaike`. Klassifitseerimistäpsus tõuseb 46.5% -> 56.4%.")
    return save_svg("08_multinoomne_mudel_ja_koondseosed.svg", svg_footer(p))


def main() -> None:
    with open(DATA_PATH, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    files = [
        chart_01_distributions(rows),
        chart_02_age_vs_level_simple(rows),
        chart_03_genre_vs_level(rows),
        chart_04_age_genre_residuals(rows),
        chart_05_sublevels_coding(rows),
        chart_06_simpsons_paradox(rows),
        chart_07_threeway_by_genre(rows),
        chart_08_multinomial_effects(rows),
    ]
    for fp in files:
        print("Loodud:", fp)


if __name__ == "__main__":
    main()
