# -*- coding: utf-8 -*-
"""
Mitmekülgne statistiline analüüs tunnuste `vanus`, `tekstityyp` ja `keeletase`
vaheliste seoste kohta failis `dokmeta.txt`.

Kasutatavad meetodid (puhas Python 3.14 standardteek, seeme fikseeritud):
  1. Puuduvate andmete ja alamkorpuste katvuse analüüs
  2. Kahemõõtmelised risttabelid, Pearsoni chi^2, tõepäramäär G^2,
     Monte Carlo permutatsioonitestid (B = 10 000), Craméri V ja Bergsma V_corr,
     Tschuprowi T, Habermani kohandatud standardiseeritud jäägid
  3. Järjestuskorrelatsioonid (Spearmani rho, Kendalli tau-b, Goodmani-Kruskali gamma),
     Kruskal-Wallise H-test koos epsilon^2 efektisuurusega
  4. Infoteoreetilised meetmed: entroopia H, vastastikune informatsioon I(X;Y),
     Theili ebakindluskoefitsiendid U(Y|X) ja U(X|Y)
  5. Kolmemõõtmeline hierarhiline log-lineaarne mudeldamine (IPF),
     mudelite võrdlus (Delta G^2, AIC, BIC)
  6. Kihistatud analüüs tekstitüüpide ja alamkorpuse (`cYDRkpymb`) lõikes
     (Simpsoni paradoksi ja konfunderi tuvastamine)
  7. Multinoomne logistiline regressioon (Newton-Raphson / IRLS)
     šansside suhete (OR), 95% usaldusvahemike, Waldi ja LRT testidega
"""

from __future__ import annotations

import collections
import csv
import math
import os
import random
from typing import Dict, List, Sequence, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "dokmeta.txt")
REPORT_PATH = os.path.join(BASE_DIR, "vanus_tekstityyp_keeletase_seosed.txt")

AGE_ORDER = ["kuni18", "kuni26", "kuni40", "41plus"]
AGE_LABELS = {
    "kuni18": "kuni 18 a",
    "kuni26": "19–26 a (kuni26)",
    "kuni40": "27–40 a (kuni40)",
    "41plus": "41+ a",
}
BROAD_ORDER = ["A", "B", "C"]
RAW_LEVEL_ORDER = ["A", "A1", "A2", "B", "B1", "B2", "C", "C1", "C2"]
CEFR6_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]


def is_valid(val: str | None) -> bool:
    return val is not None and val != "" and val != "NA"


# ============================================================================
# Matemaatilised ja statistilised abifunktsioonid
# ============================================================================

def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def norm_sf(z: float) -> float:
    return 0.5 * math.erfc(abs(z) / math.sqrt(2.0))


def two_sided_z_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_p_series(a: float, x: float) -> float:
    """Alumine regulariseeritud mittetäielik gammafunktsioon P(a, x) astmereana."""
    if x <= 0.0:
        return 0.0
    ap = a
    term = 1.0 / a
    total = term
    for _ in range(500):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_cf(a: float, x: float) -> float:
    """Ülemine regulariseeritud mittetäielik gammafunktsioon Q(a, x) jätkumurruna."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b if abs(b) > tiny else 1.0 / tiny
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_sf(x: float, df: int) -> float:
    """Parempoolne p-väärtus P(chi^2_df >= x)."""
    if df <= 0:
        return float("nan")
    if x <= 0.0:
        return 1.0
    a = 0.5 * df
    xx = 0.5 * x
    if xx < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_p_series(a, xx)))
    return max(0.0, min(1.0, _gamma_q_cf(a, xx)))


def format_p(p: float) -> str:
    if math.isnan(p):
        return "NA"
    if p < 1e-15:
        return "< 1e-15"
    if p < 0.0001:
        return f"{p:.2e}"
    return f"{p:.6f}"


def contingency_table(
    rows: Sequence[dict],
    row_key: str,
    col_key: str,
    row_levels: Sequence[str],
    col_levels: Sequence[str],
    col_transform=lambda x: x,
) -> List[List[int]]:
    r_idx = {k: i for i, k in enumerate(row_levels)}
    c_idx = {k: j for j, k in enumerate(col_levels)}
    mat = [[0] * len(col_levels) for _ in row_levels]
    for r in rows:
        rv = r[row_key]
        cv = col_transform(r[col_key])
        if rv in r_idx and cv in c_idx:
            mat[r_idx[rv]][c_idx[cv]] += 1
    return mat


def chi2_and_assoc(mat: List[List[int]]) -> dict:
    """Arvutab risttabeli põhjal chi^2, G^2, Craméri V, V_corr, Tschuprowi T, jäägid ja infoteooria."""
    r = len(mat)
    c = len(mat[0]) if r else 0
    row_sums = [sum(row) for row in mat]
    col_sums = [sum(mat[i][j] for i in range(r)) for j in range(c)]
    n = sum(row_sums)

    chi2 = 0.0
    g2 = 0.0
    exp_lt_5 = 0
    exp_lt_1 = 0
    adj_res = [[0.0] * c for _ in range(r)]

    for i in range(r):
        for j in range(c):
            obs = mat[i][j]
            exp = row_sums[i] * col_sums[j] / n if n > 0 else 0.0
            if exp < 5.0:
                exp_lt_5 += 1
            if exp < 1.0:
                exp_lt_1 += 1
            if exp > 0.0:
                chi2 += (obs - exp) ** 2 / exp
                denom_var = exp * (1.0 - row_sums[i] / n) * (1.0 - col_sums[j] / n)
                if denom_var > 0.0:
                    adj_res[i][j] = (obs - exp) / math.sqrt(denom_var)
                if obs > 0:
                    g2 += 2.0 * obs * math.log(obs / exp)

    df = (r - 1) * (c - 1)
    p_chi2 = chi2_sf(chi2, df)
    p_g2 = chi2_sf(g2, df)

    min_dim = min(r - 1, c - 1)
    cramer_v = math.sqrt((chi2 / n) / min_dim) if n > 0 and min_dim > 0 else 0.0
    tschuprow_t = math.sqrt((chi2 / n) / math.sqrt((r - 1) * (c - 1))) if n > 0 and df > 0 else 0.0

    # Bergsma (2013) eelarvamuse suhtes korrigeeritud Craméri V
    if n > 1 and min_dim > 0:
        phi2_corr = max(0.0, chi2 / n - ((r - 1) * (c - 1)) / (n - 1))
        r_corr = r - ((r - 1) ** 2) / (n - 1)
        c_corr = c - ((c - 1) ** 2) / (n - 1)
        denom_corr = min(r_corr - 1.0, c_corr - 1.0)
        cramer_v_corr = math.sqrt(phi2_corr / denom_corr) if denom_corr > 0 else 0.0
    else:
        cramer_v_corr = 0.0

    # Infoteooria (bittides)
    h_x = -sum((rs / n) * math.log2(rs / n) for rs in row_sums if rs > 0)
    h_y = -sum((cs / n) * math.log2(cs / n) for cs in col_sums if cs > 0)
    h_xy = -sum((mat[i][j] / n) * math.log2(mat[i][j] / n) for i in range(r) for j in range(c) if mat[i][j] > 0)
    mi = max(0.0, h_x + h_y - h_xy)
    u_y_given_x = mi / h_y if h_y > 0 else 0.0
    u_x_given_y = mi / h_x if h_x > 0 else 0.0

    return {
        "n": n,
        "r": r,
        "c": c,
        "df": df,
        "chi2": chi2,
        "p_chi2": p_chi2,
        "g2": g2,
        "p_g2": p_g2,
        "cramer_v": cramer_v,
        "cramer_v_corr": cramer_v_corr,
        "tschuprow_t": tschuprow_t,
        "exp_lt_5": exp_lt_5,
        "exp_lt_1": exp_lt_1,
        "total_cells": r * c,
        "adj_res": adj_res,
        "row_sums": row_sums,
        "col_sums": col_sums,
        "h_x": h_x,
        "h_y": h_y,
        "mi_bits": mi,
        "u_y_given_x": u_y_given_x,
        "u_x_given_y": u_x_given_y,
    }


def monte_carlo_chi2_p(mat: List[List[int]], n_perm: int = 10000, seed: int = 42) -> float:
    """Monte Carlo permutatsioonitest (fikseeritud marginaalidega, reavektorite segamine)."""
    r = len(mat)
    c = len(mat[0])
    row_sums = [sum(row) for row in mat]
    col_sums = [sum(mat[i][j] for i in range(r)) for j in range(c)]
    n = sum(row_sums)

    obs_chi2 = 0.0
    for i in range(r):
        for j in range(c):
            exp = row_sums[i] * col_sums[j] / n
            if exp > 0:
                obs_chi2 += (mat[i][j] - exp) ** 2 / exp

    # Loome veeruväärtuste ja reaväärtuste listid kiireks permutatsiooniks
    col_vec: List[int] = []
    for j, cs in enumerate(col_sums):
        col_vec.extend([j] * cs)

    # Eelarvuta 1 / exp_ij
    inv_exp = [[n / (row_sums[i] * col_sums[j]) if row_sums[i] > 0 and col_sums[j] > 0 else 0.0 for j in range(c)] for i in range(r)]
    sum_expected = float(n)  # sum(E_ij) == N, seega chi^2 = sum(O_ij^2 / E_ij) - N

    rng = random.Random(seed)
    ge_count = 0
    for _ in range(n_perm):
        rng.shuffle(col_vec)
        idx = 0
        perm_sum = 0.0
        for i in range(r):
            rs = row_sums[i]
            counts = [0] * c
            end = idx + rs
            for k in range(idx, end):
                counts[col_vec[k]] += 1
            idx = end
            inv_row = inv_exp[i]
            for j in range(c):
                cnt = counts[j]
                if cnt:
                    perm_sum += cnt * cnt * inv_row[j]
        perm_chi2 = perm_sum - sum_expected
        if perm_chi2 >= obs_chi2 - 1e-12:
            ge_count += 1
    return (ge_count + 1.0) / (n_perm + 1.0)


def ordinal_stats(mat: List[List[int]], n_perm: int = 5000, seed: int = 42) -> dict:
    """
    Arvutab järjestustunnuste risttabelist Spearmani rho, Kendalli tau-b,
    Goodmani-Kruskali gamma ja permutatsiooni p-väärtuse.
    """
    r = len(mat)
    c = len(mat[0])
    row_sums = [sum(row) for row in mat]
    col_sums = [sum(mat[i][j] for i in range(r)) for j in range(c)]
    n = sum(row_sums)

    # Keskmised astakud (midranks)
    row_ranks = []
    cum = 0
    for rs in row_sums:
        row_ranks.append(cum + 0.5 * (rs + 1))
        cum += rs

    col_ranks = []
    cum = 0
    for cs in col_sums:
        col_ranks.append(cum + 0.5 * (cs + 1))
        cum += cs

    mean_r = 0.5 * (n + 1)
    mean_c = 0.5 * (n + 1)
    cov = 0.0
    var_r = 0.0
    var_c = 0.0
    for i in range(r):
        dr = row_ranks[i] - mean_r
        var_r += row_sums[i] * dr * dr
        for j in range(c):
            if mat[i][j]:
                cov += mat[i][j] * dr * (col_ranks[j] - mean_c)
    for j in range(c):
        dc = col_ranks[j] - mean_c
        var_c += col_sums[j] * dc * dc

    spearman_rho = cov / math.sqrt(var_r * var_c) if var_r > 0 and var_c > 0 else 0.0

    # Konkordantsed (P) ja diskordantsed (Q) paarid
    p_conc = 0
    q_disc = 0
    for i1 in range(r):
        for j1 in range(c):
            o1 = mat[i1][j1]
            if not o1:
                continue
            for i2 in range(i1 + 1, r):
                for j2 in range(c):
                    o2 = mat[i2][j2]
                    if not o2:
                        continue
                    if j2 > j1:
                        p_conc += o1 * o2
                    elif j2 < j1:
                        q_disc += o1 * o2

    total_pairs = n * (n - 1) // 2
    t_x = sum(rs * (rs - 1) // 2 for rs in row_sums)
    t_y = sum(cs * (cs - 1) // 2 for cs in col_sums)

    gamma = (p_conc - q_disc) / (p_conc + q_disc) if (p_conc + q_disc) > 0 else 0.0
    denom_tb = math.sqrt((total_pairs - t_x) * (total_pairs - t_y))
    tau_b = (p_conc - q_disc) / denom_tb if denom_tb > 0 else 0.0

    # Permutatsioonitest Spearmani rho jaoks (annab täpse p-väärtuse sidumistega)
    col_rank_vec: List[float] = []
    for j, cs in enumerate(col_sums):
        col_rank_vec.extend([col_ranks[j] - mean_c] * cs)

    rng = random.Random(seed)
    denom_rho = math.sqrt(var_r * var_c)
    ge_rho = 0
    for _ in range(n_perm):
        rng.shuffle(col_rank_vec)
        idx = 0
        pcov = 0.0
        for i in range(r):
            rs = row_sums[i]
            dr = row_ranks[i] - mean_r
            end = idx + rs
            pcov += dr * sum(col_rank_vec[idx:end])
            idx = end
        prho = pcov / denom_rho if denom_rho > 0 else 0.0
        if abs(prho) >= abs(spearman_rho) - 1e-12:
            ge_rho += 1
    p_perm = (ge_rho + 1.0) / (n_perm + 1.0)

    return {
        "n": n,
        "spearman_rho": spearman_rho,
        "tau_b": tau_b,
        "gamma": gamma,
        "p_perm": p_perm,
        "concordant": p_conc,
        "discordant": q_disc,
    }


def kruskal_wallis_from_table(mat: List[List[int]]) -> dict:
    """
    Kruskal-Wallise H-test sidumiste korrektsiooniga, kus read on grupid
    ja veerud on järjestatud kategooriad.
    """
    r = len(mat)
    c = len(mat[0])
    row_sums = [sum(row) for row in mat]
    col_sums = [sum(mat[i][j] for i in range(r)) for j in range(c)]
    n = sum(row_sums)

    col_ranks = []
    cum = 0
    for cs in col_sums:
        col_ranks.append(cum + 0.5 * (cs + 1))
        cum += cs

    sum_sq_over_n = 0.0
    group_mean_ranks = []
    for i in range(r):
        rs = row_sums[i]
        if rs == 0:
            group_mean_ranks.append(float("nan"))
            continue
        r_sum = sum(mat[i][j] * col_ranks[j] for j in range(c))
        group_mean_ranks.append(r_sum / rs)
        sum_sq_over_n += (r_sum ** 2) / rs

    h_raw = (12.0 / (n * (n + 1))) * sum_sq_over_n - 3.0 * (n + 1)
    tie_term = sum(cs ** 3 - cs for cs in col_sums)
    tie_corr = 1.0 - tie_term / (n ** 3 - n) if n > 1 else 1.0
    h_adj = h_raw / tie_corr if tie_corr > 0 else 0.0

    k_active = sum(1 for rs in row_sums if rs > 0)
    df = k_active - 1
    p_val = chi2_sf(h_adj, df)
    eps2 = h_adj / (n - 1) if n > 1 else 0.0
    eta2_h = (h_adj - k_active + 1) / (n - k_active) if n > k_active else 0.0

    return {
        "n": n,
        "k": k_active,
        "df": df,
        "H_raw": h_raw,
        "H": h_adj,
        "p": p_val,
        "epsilon2": eps2,
        "eta2_H": max(0.0, eta2_h),
        "group_mean_ranks": group_mean_ranks,
        "group_ns": row_sums,
    }


# ============================================================================
# 3D hierarhiline log-lineaarne mudeldamine (IPF)
# ============================================================================

def fit_ipf_3d(
    obs: List[List[List[float]]],
    model_terms: Sequence[Tuple[int, ...]],
    max_iter: int = 500,
    tol: float = 1e-10,
) -> dict:
    """
    Sobitab 3D hierarhilise log-lineaarse mudeli (dimensioonid 0=V, 1=T, 2=K)
    kasutades Iterative Proportional Fitting (IPF) algoritmi.
    """
    nv = len(obs)
    nt = len(obs[0])
    nk = len(obs[0][0])

    total = sum(obs[i][j][k] for i in range(nv) for j in range(nt) for k in range(nk))

    # Vajalikud marginaalsummad
    def get_marginal(arr, axes: Tuple[int, ...]):
        if axes == (0,):
            return [sum(arr[i][j][k] for j in range(nt) for k in range(nk)) for i in range(nv)]
        if axes == (1,):
            return [sum(arr[i][j][k] for i in range(nv) for k in range(nk)) for j in range(nt)]
        if axes == (2,):
            return [sum(arr[i][j][k] for i in range(nv) for j in range(nt)) for k in range(nk)]
        if axes == (0, 1):
            return [[sum(arr[i][j][k] for k in range(nk)) for j in range(nt)] for i in range(nv)]
        if axes == (0, 2):
            return [[sum(arr[i][j][k] for j in range(nt)) for k in range(nk)] for i in range(nv)]
        if axes == (1, 2):
            return [[sum(arr[i][j][k] for i in range(nv)) for k in range(nk)] for j in range(nt)]
        raise ValueError(f"Unsupported axes: {axes}")

    targets = {axes: get_marginal(obs, axes) for axes in model_terms}
    fit = [[[1.0 for _ in range(nk)] for _ in range(nt)] for _ in range(nv)]

    for _ in range(max_iter):
        max_diff = 0.0
        for axes in model_terms:
            cur = get_marginal(fit, axes)
            tgt = targets[axes]
            if axes == (0,):
                for i in range(nv):
                    scale = tgt[i] / cur[i] if cur[i] > 0 else 0.0
                    max_diff = max(max_diff, abs(tgt[i] - cur[i]))
                    for j in range(nt):
                        for k in range(nk):
                            fit[i][j][k] *= scale
            elif axes == (1,):
                for j in range(nt):
                    scale = tgt[j] / cur[j] if cur[j] > 0 else 0.0
                    max_diff = max(max_diff, abs(tgt[j] - cur[j]))
                    for i in range(nv):
                        for k in range(nk):
                            fit[i][j][k] *= scale
            elif axes == (2,):
                for k in range(nk):
                    scale = tgt[k] / cur[k] if cur[k] > 0 else 0.0
                    max_diff = max(max_diff, abs(tgt[k] - cur[k]))
                    for i in range(nv):
                        for j in range(nt):
                            fit[i][j][k] *= scale
            elif axes == (0, 1):
                for i in range(nv):
                    for j in range(nt):
                        scale = tgt[i][j] / cur[i][j] if cur[i][j] > 0 else 0.0
                        max_diff = max(max_diff, abs(tgt[i][j] - cur[i][j]))
                        for k in range(nk):
                            fit[i][j][k] *= scale
            elif axes == (0, 2):
                for i in range(nv):
                    for k in range(nk):
                        scale = tgt[i][k] / cur[i][k] if cur[i][k] > 0 else 0.0
                        max_diff = max(max_diff, abs(tgt[i][k] - cur[i][k]))
                        for j in range(nt):
                            fit[i][j][k] *= scale
            elif axes == (1, 2):
                for j in range(nt):
                    for k in range(nk):
                        scale = tgt[j][k] / cur[j][k] if cur[j][k] > 0 else 0.0
                        max_diff = max(max_diff, abs(tgt[j][k] - cur[j][k]))
                        for i in range(nv):
                            fit[i][j][k] *= scale
        if max_diff < tol:
            break

    # Deviance G^2 ja Pearsoni chi^2
    g2 = 0.0
    chi2 = 0.0
    fitted_zero_cells = 0
    for i in range(nv):
        for j in range(nt):
            for k in range(nk):
                o = obs[i][j][k]
                m = fit[i][j][k]
                if m <= 1e-12:
                    fitted_zero_cells += 1
                if o > 0 and m > 0:
                    g2 += 2.0 * o * math.log(o / m)
                if m > 0:
                    chi2 += (o - m) ** 2 / m

    # Parameetrite arv (nominaalne hierarhiline loendus)
    n_params = 1 + (nv - 1) + (nt - 1) + (nk - 1)
    if (0, 1) in model_terms:
        n_params += (nv - 1) * (nt - 1)
    if (0, 2) in model_terms:
        n_params += (nv - 1) * (nk - 1)
    if (1, 2) in model_terms:
        n_params += (nt - 1) * (nk - 1)

    total_cells = nv * nt * nk
    df_nom = total_cells - n_params
    df_eff = max(1, df_nom - fitted_zero_cells)

    # Log-likelihood (multinoomne / Poissoni tuum G^2 võrdluseks: AIC = G^2 + 2*k, BIC = G^2 + k*ln(N))
    # Deviance-põhine AIC/BIC on täpne samal tabelil mudelite võrdlemiseks (konstantne nihe sama)
    aic_g2 = g2 + 2.0 * n_params
    bic_g2 = g2 + n_params * math.log(total)

    return {
        "g2": g2,
        "chi2": chi2,
        "df_nom": df_nom,
        "df_eff": df_eff,
        "fitted_zeros": fitted_zero_cells,
        "n_params": n_params,
        "p_nom": chi2_sf(g2, df_nom),
        "p_eff": chi2_sf(g2, df_eff),
        "aic_g2": aic_g2,
        "bic_g2": bic_g2,
        "fit": fit,
    }


# ============================================================================
# Multinoomne logistiline regressioon (Newton-Raphson)
# ============================================================================

def invert_matrix(mat: List[List[float]]) -> List[List[float]]:
    """Gauss-Jordani maatriksi pööramine osalise valikuga (partial pivoting)."""
    n = len(mat)
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(mat)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-14:
            raise ValueError("Singulaarne Hessian-maatriks")
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        piv = aug[col][col]
        for j in range(2 * n):
            aug[col][j] /= piv
        for r in range(n):
            if r != col and aug[r][col] != 0.0:
                factor = aug[r][col]
                for j in range(2 * n):
                    aug[r][j] -= factor * aug[col][j]
    return [row[n:] for row in aug]


def solve_linear(a: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    aug = [a[i][:] + [b[i]] for i in range(n)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-14:
            raise ValueError("Singulaarne süsteem")
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        piv = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= piv
        for r in range(n):
            if r != col and aug[r][col] != 0.0:
                factor = aug[r][col]
                for j in range(col, n + 1):
                    aug[r][j] -= factor * aug[col][j]
    return [aug[i][n] for i in range(n)]


def fit_multinomial_logit(
    design_rows: List[Tuple[List[float], List[int]]],
    n_classes: int = 3,
    max_iter: int = 100,
    tol: float = 1e-10,
) -> dict:
    """
    Sobitab multinoomse logistilise regressiooni (klass 0 on baasklass)
    koondatud sagedusandmetel (x_vec, [c0, c1, c2]) Newton-Raphsoni meetodiga.
    """
    p = len(design_rows[0][0])
    k_free = n_classes - 1  # klassid 1 ja 2
    dim = k_free * p
    beta = [0.0] * dim

    def eval_ll_grad_hess(b: List[float]):
        ll = 0.0
        grad = [0.0] * dim
        hess = [[0.0] * dim for _ in range(dim)]
        correct_pred = 0
        total_n = 0

        for x, counts in design_rows:
            n_i = sum(counts)
            if n_i == 0:
                continue
            total_n += n_i
            etas = [0.0]
            for c in range(k_free):
                offset = c * p
                etas.append(sum(b[offset + j] * x[j] for j in range(p)))
            max_eta = max(etas)
            exps = [math.exp(e - max_eta) for e in etas]
            sum_exp = sum(exps)
            probs = [e / sum_exp for e in exps]

            best_cls = max(range(n_classes), key=lambda idx: probs[idx])
            correct_pred += counts[best_cls]

            for c_idx in range(n_classes):
                if counts[c_idx] > 0:
                    ll += counts[c_idx] * math.log(max(probs[c_idx], 1e-300))

            for c in range(k_free):
                cls_id = c + 1
                diff = counts[cls_id] - n_i * probs[cls_id]
                off_c = c * p
                for j in range(p):
                    grad[off_c + j] += diff * x[j]

                for c2 in range(c, k_free):
                    cls_id2 = c2 + 1
                    w = n_i * (probs[cls_id] * ((1.0 if c == c2 else 0.0) - probs[cls_id2]))
                    off_c2 = c2 * p
                    for j1 in range(p):
                        xj1 = x[j1]
                        if xj1 == 0.0:
                            continue
                        for j2 in range(p):
                            if x[j2] != 0.0:
                                val = w * xj1 * x[j2]
                                hess[off_c + j1][off_c2 + j2] += val
                                if c != c2:
                                    hess[off_c2 + j2][off_c + j1] += val
        return ll, grad, hess, correct_pred, total_n

    ll, grad, hess, correct_pred, total_n = eval_ll_grad_hess(beta)
    converged = False
    for it in range(max_iter):
        if max(abs(g) for g in grad) < tol:
            converged = True
            break
        try:
            step = solve_linear(hess, grad)
        except ValueError:
            # Väike ridge stabiliseerimiseks ainult singulaarsuse korral
            reg_hess = [row[:] for row in hess]
            for d in range(dim):
                reg_hess[d][d] += 1e-6
            step = solve_linear(reg_hess, grad)

        # Backtracking line search
        alpha = 1.0
        while alpha > 1e-8:
            cand = [beta[d] + alpha * step[d] for d in range(dim)]
            cand_ll, _, _, _, _ = eval_ll_grad_hess(cand)
            if cand_ll >= ll - 1e-12:
                beta = cand
                break
            alpha *= 0.5
        ll, grad, hess, correct_pred, total_n = eval_ll_grad_hess(beta)

    if max(abs(g) for g in grad) < tol:
        converged = True

    cov = invert_matrix(hess)
    ses = [math.sqrt(max(0.0, cov[d][d])) for d in range(dim)]

    return {
        "beta": beta,
        "se": ses,
        "cov": cov,
        "ll": ll,
        "n_params": dim,
        "n": total_n,
        "accuracy": correct_pred / total_n if total_n > 0 else 0.0,
        "converged": converged,
        "max_grad": max(abs(g) for g in grad),
    }


def main() -> None:
    with open(DATA_PATH, "r", encoding="utf-8", newline="") as f:
        all_rows = list(csv.DictReader(f))

    n_total = len(all_rows)
    n_v = sum(is_valid(r["vanus"]) for r in all_rows)
    n_t = sum(is_valid(r["tekstityyp"]) for r in all_rows)
    n_k = sum(is_valid(r["keeletase"]) for r in all_rows)

    rows_vk = [r for r in all_rows if is_valid(r["vanus"]) and is_valid(r["keeletase"])]
    rows_vt = [r for r in all_rows if is_valid(r["vanus"]) and is_valid(r["tekstityyp"])]
    rows_tk = [r for r in all_rows if is_valid(r["tekstityyp"]) and is_valid(r["keeletase"])]
    rows_vtk = [
        r for r in all_rows
        if is_valid(r["vanus"]) and is_valid(r["tekstityyp"]) and is_valid(r["keeletase"])
    ]
    rows_learners = [r for r in rows_vtk if r["korpus"] != "cYDRkpymb"]
    rows_non_est_l1 = [r for r in rows_vtk if r["emakeel"] != "eesti"]

    lines: List[str] = []
    add = lines.append

    add("=" * 84)
    add("EESTI KEELE KORPUSE DOKUMENTIDE METAAANDMETE STATISTILINE ANALÜÜS")
    add("Seosed tunnuste `vanus`, `tekstityyp` ja `keeletase` vahel")
    add("Allikas: dokmeta.txt (https://www.tlu.ee/~jaagup/andmed/keel/korpus/dokmeta.txt)")
    add("=" * 84)
    add("")

    # ------------------------------------------------------------------------
    # 1. ANDMESTIKU KATVUS JA PUUDUVAD VÄÄRTUSED
    # ------------------------------------------------------------------------
    add("1. ANDMESTIKU KATVUS, PUUDUVAD ANDMED JA ALAMKORPUSTE KOOSSEIS")
    add("-" * 84)
    add(f"Kogutabeli maht:                  {n_total:>6} rida (13 veergu)")
    add(f"Kehtiv `vanus`:                   {n_v:>6} ({100*n_v/n_total:5.1f}%)")
    add(f"Kehtiv `tekstityyp`:              {n_t:>6} ({100*n_t/n_total:5.1f}%)")
    add(f"Kehtiv `keeletase`:               {n_k:>6} ({100*n_k/n_total:5.1f}%)")
    add(f"Paarikaupa täielikud (vanus+tase): {len(rows_vk):>5} ({100*len(rows_vk)/n_total:5.1f}%)")
    add(f"Paarikaupa täielikud (vanus+tüüp): {len(rows_vt):>5} ({100*len(rows_vt)/n_total:5.1f}%)")
    add(f"Paarikaupa täielikud (tüüp+tase):  {len(rows_tk):>5} ({100*len(rows_tk)/n_total:5.1f}%)")
    add(f"Kõik 3 tunnust täielikud (V+T+K):  {len(rows_vtk):>5} ({100*len(rows_vtk)/n_total:5.1f}%)")
    add("")

    korp_all = collections.Counter(r["korpus"] for r in all_rows)
    korp_vtk = collections.Counter(r["korpus"] for r in rows_vtk)
    add("Täieliku kolmikvalimi (N = 3 634) jaotus alamkorpuste (`korpus`) lõikes:")
    for kp, cnt_all in korp_all.most_common():
        cnt_vtk = korp_vtk.get(kp, 0)
        l1_est = sum(1 for r in rows_vtk if r["korpus"] == kp and r["emakeel"] == "eesti")
        add(f"  - {kp:<10}: koguandmestikus {cnt_all:>5}, täielikke V+T+K {cnt_vtk:>5} "
            f"({100*cnt_vtk/cnt_all:5.1f}%), sh emakeel='eesti': {l1_est}")
    add("")
    add("KRIITILINE METODOLOOGILINE TÄHELEPANEK:")
    add("  1) Suurim alamkorpus `clWmOIrLa` (8 110 rida) ei sisalda täielikke V+T+K")
    add("     kombinatsioone; 92.7% täisvalimist pärineb korpusest `cFOoRQekA` (3 368 rida).")
    add("  2) Alamkorpus `cYDRkpymb` (181 täisvaatlust) koosneb peaaegu täielikult")
    add("     eesti emakeelega autoritest (175/181) ja C2-taseme arvamuslugudest (179/181).")
    add("     Seetõttu tehakse allpool lisaks koguvalimile ka tundlikkusanalüüs ilma")
    add("     korpuseta `cYDRkpymb` (õppijakeskne alamvalim N = 3 453) ning ilma")
    add("     eesti emakeelega kirjutajateta (N = 3 412).")
    add("")

    # ------------------------------------------------------------------------
    # 2. KAHEMÕÕTMELISED SEOSED
    # ------------------------------------------------------------------------
    add("2. KAHEMÕÕTMELISED SEOSED (BIVARIAATNE STATISTIKA)")
    add("-" * 84)

    # 2A: vanus x keeletase (lai skaala A, B, C) - kogu paarikaupa valim
    add("2.1. VANUS x KEELETASE (koondtasemed A, B, C; kogu paarikaupa valim, N = 3 714)")
    mat_vk_broad = contingency_table(rows_vk, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
    st_vk_broad = chi2_and_assoc(mat_vk_broad)
    mc_vk_broad = monte_carlo_chi2_p(mat_vk_broad, n_perm=10000, seed=42)
    ord_vk_broad = ordinal_stats(mat_vk_broad, n_perm=5000, seed=42)
    kw_vk_broad = kruskal_wallis_from_table(mat_vk_broad)

    add("  Risttabel (sagedused, sulgudes reaprotsent ja kohandatud jääk z_ij):")
    add(f"  {'Vanus':<10} | {'A':>19} | {'B':>19} | {'C':>19} | {'Kokku':>6}")
    add("  " + "-" * 80)
    for i, v in enumerate(AGE_ORDER):
        rs = st_vk_broad["row_sums"][i]
        cells = []
        for j in range(3):
            cnt = mat_vk_broad[i][j]
            pct = 100.0 * cnt / rs
            z = st_vk_broad["adj_res"][i][j]
            cells.append(f"{cnt:>4} ({pct:4.1f}%, z={z:+5.1f})")
        add(f"  {v:<10} | {cells[0]:>19} | {cells[1]:>19} | {cells[2]:>19} | {rs:>6}")
    add("")
    add(f"  Pearson chi^2 = {st_vk_broad['chi2']:.2f} (df = {st_vk_broad['df']}, p = {format_p(st_vk_broad['p_chi2'])})")
    add(f"  Tõepäramäär G^2 = {st_vk_broad['g2']:.2f} (p = {format_p(st_vk_broad['p_g2'])})")
    add(f"  Monte Carlo permutatsiooni p (10 000 kordust) = {format_p(mc_vk_broad)}")
    add(f"  Craméri V = {st_vk_broad['cramer_v']:.4f} | Korrigeeritud V_corr = {st_vk_broad['cramer_v_corr']:.4f} | Tschuprowi T = {st_vk_broad['tschuprow_t']:.4f}")
    add(f"  Järjestuskorrelatsioon: Spearmani rho = {ord_vk_broad['spearman_rho']:+.4f}, Kendalli tau_b = {ord_vk_broad['tau_b']:+.4f}, "
        f"Goodmani-Kruskali gamma = {ord_vk_broad['gamma']:+.4f} (perm. p = {format_p(ord_vk_broad['p_perm'])})")
    add(f"  Kruskal-Wallise H = {kw_vk_broad['H']:.2f} (df = {kw_vk_broad['df']}, p = {format_p(kw_vk_broad['p'])}, epsilon^2 = {kw_vk_broad['epsilon2']:.4f})")
    add(f"  Infoteooria: I(V;K) = {st_vk_broad['mi_bits']:.4f} bitti | Theili U(K|V) = {st_vk_broad['u_y_given_x']:.4f} | U(V|K) = {st_vk_broad['u_x_given_y']:.4f}")
    add("  -> Märkus: koguvalimis on `41plus` rühmas tugev C-taseme tipp "
        f"(z = {st_vk_broad['adj_res'][3][2]:+.1f}, {100*mat_vk_broad[3][2]/st_vk_broad['row_sums'][3]:.1f}%),")
    add("     kuid järgmises punktis näeme, et see on põhjustatud alamkorpusest `cYDRkpymb`!")
    add("")

    # 2.1b Täpne 9-tasemeline skaala + 6-astmeline CEFR skaala
    add("2.1b. VANUS x KEELETASE täpsel 9-tasemelisel skaalal (A, A1, A2, B, B1, B2, C, C1, C2; N = 3 714)")
    mat_vk_raw = contingency_table(rows_vk, "vanus", "keeletase", AGE_ORDER, RAW_LEVEL_ORDER)
    st_vk_raw = chi2_and_assoc(mat_vk_raw)
    mc_vk_raw = monte_carlo_chi2_p(mat_vk_raw, n_perm=10000, seed=42)
    add(f"  Pearson chi^2 = {st_vk_raw['chi2']:.2f} (df = {st_vk_raw['df']}, p = {format_p(st_vk_raw['p_chi2'])}, "
        f"Monte Carlo p = {format_p(mc_vk_raw)})")
    add(f"  Craméri V = {st_vk_raw['cramer_v']:.4f} | Korrigeeritud V_corr = {st_vk_raw['cramer_v_corr']:.4f} | "
        f"Theili U(K|V) = {st_vk_raw['u_y_given_x']:.4f}")
    add(f"  Oodatava sagedusega < 5 lahtreid: {st_vk_raw['exp_lt_5']} / {st_vk_raw['total_cells']} (mistõttu Monte Carlo test on oluline)")

    # Ainult alatasemetega read (A1..C2)
    rows_vk_cefr6 = [r for r in rows_vk if r["keeletase"] in CEFR6_ORDER]
    mat_vk_cefr6 = contingency_table(rows_vk_cefr6, "vanus", "keeletase", AGE_ORDER, CEFR6_ORDER)
    ord_vk_cefr6 = ordinal_stats(mat_vk_cefr6, n_perm=5000, seed=42)
    kw_vk_cefr6 = kruskal_wallis_from_table(mat_vk_cefr6)
    add(f"  Alatasemetega alamvalim (A1–C2 täpsusega märgendatud, N = {ord_vk_cefr6['n']}):")
    add(f"    Spearmani rho = {ord_vk_cefr6['spearman_rho']:+.4f}, Kendalli tau_b = {ord_vk_cefr6['tau_b']:+.4f}, "
        f"gamma = {ord_vk_cefr6['gamma']:+.4f} (perm. p = {format_p(ord_vk_cefr6['p_perm'])})")
    add(f"    Kruskal-Wallise H = {kw_vk_cefr6['H']:.2f} (p = {format_p(kw_vk_cefr6['p'])}, epsilon^2 = {kw_vk_cefr6['epsilon2']:.4f})")
    add("")

    # 2.1c Vanus x Keeletase ILMA korpuseta cYDRkpymb (õppijate põhihulk)
    add("2.1c. VANUS x KEELETASE ilma korpuseta `cYDRkpymb` (õppijad, N = 3 533 paarikaupa)")
    rows_vk_learn = [r for r in rows_vk if r["korpus"] != "cYDRkpymb"]
    mat_vk_learn = contingency_table(rows_vk_learn, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
    st_vk_learn = chi2_and_assoc(mat_vk_learn)
    mc_vk_learn = monte_carlo_chi2_p(mat_vk_learn, n_perm=10000, seed=42)
    ord_vk_learn = ordinal_stats(mat_vk_learn, n_perm=5000, seed=42)
    kw_vk_learn = kruskal_wallis_from_table(mat_vk_learn)

    add(f"  {'Vanus':<10} | {'A':>19} | {'B':>19} | {'C':>19} | {'Kokku':>6}")
    add("  " + "-" * 80)
    for i, v in enumerate(AGE_ORDER):
        rs = st_vk_learn["row_sums"][i]
        cells = []
        for j in range(3):
            cnt = mat_vk_learn[i][j]
            pct = 100.0 * cnt / rs
            z = st_vk_learn["adj_res"][i][j]
            cells.append(f"{cnt:>4} ({pct:4.1f}%, z={z:+5.1f})")
        add(f"  {v:<10} | {cells[0]:>19} | {cells[1]:>19} | {cells[2]:>19} | {rs:>6}")
    add("")
    add(f"  Pearson chi^2 = {st_vk_learn['chi2']:.2f} (df = {st_vk_learn['df']}, p = {format_p(st_vk_learn['p_chi2'])}, MC p = {format_p(mc_vk_learn)})")
    add(f"  Craméri V = {st_vk_learn['cramer_v']:.4f} | Korrigeeritud V_corr = {st_vk_learn['cramer_v_corr']:.4f}")
    add(f"  Järjestuskorrelatsioon: Spearmani rho = {ord_vk_learn['spearman_rho']:+.4f}, Kendalli tau_b = {ord_vk_learn['tau_b']:+.4f}, "
        f"gamma = {ord_vk_learn['gamma']:+.4f} (perm. p = {format_p(ord_vk_learn['p_perm'])})")
    add(f"  Kruskal-Wallise H = {kw_vk_learn['H']:.2f} (p = {format_p(kw_vk_learn['p'])}, epsilon^2 = {kw_vk_learn['epsilon2']:.4f})")
    p_a_41 = 100.0 * mat_vk_learn[3][0] / st_vk_learn["row_sums"][3]
    p_a_40 = 100.0 * mat_vk_learn[2][0] / st_vk_learn["row_sums"][2]
    p_bc_18 = 100.0 * (mat_vk_learn[0][1] + mat_vk_learn[0][2]) / st_vk_learn["row_sums"][0]
    add("  -> PÕHITULEMUS (Simpsoni paradoks): Kui eemaldada `cYDRkpymb`, pöördub seos")
    add(f"     selgelt NEGATIIVSEKS (rho = {ord_vk_learn['spearman_rho']:+.4f}): vanematel õppijatel on A-taseme")
    add(f"     osakaal kõrgeim (`41plus` {p_a_41:.1f}%, `kuni40` {p_a_40:.1f}%) ja noorematel enam B/C-taset (`kuni18` {p_bc_18:.1f}% B+C).")
    add("")

    # 2.2 VANUS x TEKSTITÜÜP
    add("2.2. VANUS x TEKSTITÜÜP (paarikaupa täielik valim, N = 3 847)")
    genres_vt = sorted(set(r["tekstityyp"] for r in rows_vt))
    mat_vt = contingency_table(rows_vt, "vanus", "tekstityyp", AGE_ORDER, genres_vt)
    st_vt = chi2_and_assoc(mat_vt)
    mc_vt = monte_carlo_chi2_p(mat_vt, n_perm=10000, seed=42)
    add(f"  Pearson chi^2 = {st_vt['chi2']:.2f} (df = {st_vt['df']}, p = {format_p(st_vt['p_chi2'])}, MC p = {format_p(mc_vt)})")
    add(f"  Tõepäramäär G^2 = {st_vt['g2']:.2f} (p = {format_p(st_vt['p_g2'])})")
    add(f"  Craméri V = {st_vt['cramer_v']:.4f} | Korrigeeritud V_corr = {st_vt['cramer_v_corr']:.4f} | Tschuprowi T = {st_vt['tschuprow_t']:.4f}")
    add(f"  Infoteooria: I(V;T) = {st_vt['mi_bits']:.4f} bitti | U(T|V) = {st_vt['u_y_given_x']:.4f} | U(V|T) = {st_vt['u_x_given_y']:.4f}")
    add("  Suurimad standardiseeritud jäägid (|z| > 3.29; Bonferroni lävi p<0.001):")
    res_vt_list = []
    for i, v in enumerate(AGE_ORDER):
        for j, g in enumerate(genres_vt):
            z = st_vt["adj_res"][i][j]
            if abs(z) > 3.29:
                exp = st_vt["row_sums"][i] * st_vt["col_sums"][j] / st_vt["n"]
                res_vt_list.append((abs(z), z, v, g, mat_vt[i][j], exp))
    for _, z, v, g, obs, exp in sorted(res_vt_list, reverse=True)[:12]:
        suund = "ÜLEesindatud" if z > 0 else "ALAesindatud"
        add(f"    - {v:<7} x {g:<14}: obs={obs:>4}, oodatav={exp:>6.1f}, z={z:+6.2f} ({suund})")
    add("")

    # 2.3 TEKSTITÜÜP x KEELETASE
    add("2.3. TEKSTITÜÜP x KEELETASE (koondtasemed A, B, C; paarikaupa valim, N = 3 639)")
    genres_tk = sorted(set(r["tekstityyp"] for r in rows_tk))
    mat_tk = contingency_table(rows_tk, "tekstityyp", "keeletase", genres_tk, BROAD_ORDER, lambda s: s[0])
    st_tk = chi2_and_assoc(mat_tk)
    mc_tk = monte_carlo_chi2_p(mat_tk, n_perm=10000, seed=42)
    kw_tk = kruskal_wallis_from_table(mat_tk)
    add(f"  {'Tekstitüüp':<14} | {'A':>14} | {'B':>14} | {'C':>14} | {'Kokku':>6} | {'Keskm.astak':>11}")
    add("  " + "-" * 84)
    for i, g in enumerate(genres_tk):
        rs = st_tk["row_sums"][i]
        cells = []
        for j in range(3):
            cnt = mat_tk[i][j]
            pct = 100.0 * cnt / rs
            cells.append(f"{cnt:>4} ({pct:4.1f}%)")
        mr = kw_tk["group_mean_ranks"][i]
        add(f"  {g:<14} | {cells[0]:>14} | {cells[1]:>14} | {cells[2]:>14} | {rs:>6} | {mr:>11.1f}")
    add("")
    add(f"  Pearson chi^2 = {st_tk['chi2']:.2f} (df = {st_tk['df']}, p = {format_p(st_tk['p_chi2'])}, MC p = {format_p(mc_tk)})")
    add(f"  Tõepäramäär G^2 = {st_tk['g2']:.2f} (p = {format_p(st_tk['p_g2'])})")
    add(f"  Craméri V = {st_tk['cramer_v']:.4f} | Korrigeeritud V_corr = {st_tk['cramer_v_corr']:.4f} | Tschuprowi T = {st_tk['tschuprow_t']:.4f}")
    add(f"  Kruskal-Wallise H = {kw_tk['H']:.2f} (df = {kw_tk['df']}, p = {format_p(kw_tk['p'])}, epsilon^2 = {kw_tk['epsilon2']:.4f})")
    add(f"  Infoteooria: I(T;K) = {st_tk['mi_bits']:.4f} bitti | U(K|T) = {st_tk['u_y_given_x']:.4f} | U(T|K) = {st_tk['u_x_given_y']:.4f}")

    # Ilma cYDRkpymb-ta tekstitüüp x keeletase
    rows_tk_learn = [r for r in rows_tk if r["korpus"] != "cYDRkpymb"]
    genres_tk_l = sorted(set(r["tekstityyp"] for r in rows_tk_learn))
    mat_tk_l = contingency_table(rows_tk_learn, "tekstityyp", "keeletase", genres_tk_l, BROAD_ORDER, lambda s: s[0])
    st_tk_l = chi2_and_assoc(mat_tk_l)
    kw_tk_l = kruskal_wallis_from_table(mat_tk_l)
    add(f"  Ilma `cYDRkpymb`-ta (N = {st_tk_l['n']}): chi^2 = {st_tk_l['chi2']:.2f} (df = {st_tk_l['df']}, p = {format_p(st_tk_l['p_chi2'])}), "
        f"Craméri V = {st_tk_l['cramer_v']:.4f}, V_corr = {st_tk_l['cramer_v_corr']:.4f}, Kruskal-Wallise epsilon^2 = {kw_tk_l['epsilon2']:.4f}")
    add("  -> Järeldus: tekstitüüp selgitab keeletaseme varieeruvusest oluliselt rohkem")
    add(f"     (V_corr = {st_tk_l['cramer_v_corr']:.4f}–{st_tk['cramer_v_corr']:.4f}, "
        f"epsilon^2 = {kw_tk_l['epsilon2']:.4f}–{kw_tk['epsilon2']:.4f}, U(K|T) = {st_tk_l['u_y_given_x']:.4f}–{st_tk['u_y_given_x']:.4f})")
    add(f"     kui vanus (V_corr = {st_vk_learn['cramer_v_corr']:.4f}–{st_vk_broad['cramer_v_corr']:.4f}, "
        f"epsilon^2 = {kw_vk_learn['epsilon2']:.4f}–{kw_vk_broad['epsilon2']:.4f}).")
    add("")

    # ------------------------------------------------------------------------
    # 3. KOLMEMÕÕTMELINE HIERARHILINE LOG-LINEAARNE MUDELDAMINE (IPF)
    # ------------------------------------------------------------------------
    add("3. KOLMEMÕÕTMELINE HIERARHILINE LOG-LINEAARNE MUDELDAMINE (IPF)")
    add("-" * 84)
    add("Eesmärk: testida tinglikku sõltumatust ja kolmikinteraktsiooni [VTK]")
    add("üheaegselt kõigi kolme tunnuse vahel täielikul valimil.")
    add("")

    def run_loglinear_block(label: str, subset_rows: List[dict], min_genre_n: int = 30) -> None:
        g_counts = collections.Counter(r["tekstityyp"] for r in subset_rows)
        kept_genres = sorted([g for g, cnt in g_counts.items() if cnt >= min_genre_n])
        has_other = any(cnt < min_genre_n for cnt in g_counts.values())
        genre_list = kept_genres + (["muu_vaike"] if has_other else [])
        g_map = {g: g for g in kept_genres}
        for g, cnt in g_counts.items():
            if cnt < min_genre_n:
                g_map[g] = "muu_vaike"

        nv, nt, nk = len(AGE_ORDER), len(genre_list), len(BROAD_ORDER)
        obs = [[[0.0 for _ in range(nk)] for _ in range(nt)] for _ in range(nv)]
        v_idx = {v: i for i, v in enumerate(AGE_ORDER)}
        g_idx = {g: j for j, g in enumerate(genre_list)}
        k_idx = {k: m for m, k in enumerate(BROAD_ORDER)}
        for r in subset_rows:
            obs[v_idx[r["vanus"]]][g_idx[g_map[r["tekstityyp"]]]][k_idx[r["keeletase"][0]]] += 1.0

        models = [
            ("[V][T][K] (täielik sõltumatus)", ((0,), (1,), (2,))),
            ("[VT][K] (K sõltumatu V,T-st)", ((0, 1), (2,))),
            ("[VK][T] (T sõltumatu V,K-st)", ((0, 2), (1,))),
            ("[TK][V] (V sõltumatu T,K-st)", ((1, 2), (0,))),
            ("[VT][TK] (V ja K sõltumatud | T)", ((0, 1), (1, 2))),
            ("[VK][TK] (V ja T sõltumatud | K)", ((0, 2), (1, 2))),
            ("[VT][VK] (T ja K sõltumatud | V)", ((0, 1), (0, 2))),
            ("[VT][VK][TK] (kõik paarismõjud)", ((0, 1), (0, 2), (1, 2))),
        ]

        add(f"{label} (N = {len(subset_rows)}, tabel {nv} x {nt} x {nk} = {nv*nt*nk} lahtrit):")
        add(f"  Harvad žanrid (< {min_genre_n} rida) koondatud: {'jah -> muu_vaike' if has_other else 'ei'}")
        add(f"  {'Mudel':<35} | {'G^2':>9} | {'df_nom':>6} | {'p_nom':>10} | {'AIC(G^2)':>9} | {'BIC(G^2)':>9}")
        add("  " + "-" * 88)
        results = {}
        for name, terms in models:
            res = fit_ipf_3d(obs, terms)
            results[name] = res
            add(f"  {name:<35} | {res['g2']:>9.2f} | {res['df_nom']:>6} | {format_p(res['p_nom']):>10} | {res['aic_g2']:>9.1f} | {res['bic_g2']:>9.1f}")
        add(f"  [VTK] (küllastunud mudel)           |      0.00 |      0 |          - | {2*nv*nt*nk:>9.1f} | {nv*nt*nk*math.log(len(subset_rows)):>9.1f}")
        add("")

        # Pesastatud mudelite võrdlused (Delta G^2)
        r_all2 = results["[VT][VK][TK] (kõik paarismõjud)"]
        r_no_vk = results["[VT][TK] (V ja K sõltumatud | T)"]
        r_no_tk = results["[VT][VK] (T ja K sõltumatud | V)"]
        r_no_vt = results["[VK][TK] (V ja T sõltumatud | K)"]

        d_vk = r_no_vk["g2"] - r_all2["g2"]
        df_vk = r_no_vk["df_nom"] - r_all2["df_nom"]
        d_tk = r_no_tk["g2"] - r_all2["g2"]
        df_tk = r_no_tk["df_nom"] - r_all2["df_nom"]
        d_vt = r_no_vt["g2"] - r_all2["g2"]
        df_vt = r_no_vt["df_nom"] - r_all2["df_nom"]

        add("  Pesastatud osaliste seoste testid (Delta G^2 eelmise kahe mudeli vahel):")
        add(f"    - Osaline VK (vanus x tase | tekstitüüp):  Delta G^2 = {d_vk:>7.2f}, df = {df_vk:>2}, p = {format_p(chi2_sf(d_vk, df_vk))}")
        add(f"    - Osaline TK (tüüp x tase  | vanus):       Delta G^2 = {d_tk:>7.2f}, df = {df_tk:>2}, p = {format_p(chi2_sf(d_tk, df_tk))}")
        add(f"    - Osaline VT (vanus x tüüp | keeletase):   Delta G^2 = {d_vt:>7.2f}, df = {df_vt:>2}, p = {format_p(chi2_sf(d_vt, df_vt))}")
        add(f"    - Kolmikmõju [VTK] ([VT][VK][TK] vs küllastunud): "
            f"G^2 = {r_all2['g2']:.2f}, df_nom = {r_all2['df_nom']} (df_eff = {r_all2['df_eff']}), "
            f"p_eff = {format_p(r_all2['p_eff'])}")
        add("")
        return {
            "d_vk": d_vk, "df_vk": df_vk, "p_vk": chi2_sf(d_vk, df_vk),
            "d_tk": d_tk, "df_tk": df_tk, "p_tk": chi2_sf(d_tk, df_tk),
            "d_vt": d_vt, "df_vt": df_vt, "p_vt": chi2_sf(d_vt, df_vt),
            "g2_3way": r_all2["g2"], "p_3way": r_all2["p_eff"],
        }

    ll_all = run_loglinear_block("3.1. Kogu täielik valim", rows_vtk, min_genre_n=30)
    ll_learn = run_loglinear_block("3.2. Õppijate alamvalim (ilma `cYDRkpymb`-ta)", rows_learners, min_genre_n=30)

    # ------------------------------------------------------------------------
    # 4. KIHISTATUD ANALÜÜS TEKSTITÜÜPIDE KAUPA (SIMPSONI PARADOKS)
    # ------------------------------------------------------------------------
    add("4. KIHISTATUD ANALÜÜS: VANUSE JA KEELETASEME SEOS TEKSTITÜÜPIDE SEES")
    add("-" * 84)
    add("Kontrollime, kas vanuse ja keeletaseme vaheline seos püsib ühesugusena")
    add("iga tekstitüübi sees eraldi (N >= 25; koondtasemed A, B, C).")
    add("")
    add(f"  {'Tekstitüüp':<14} | {'N':>5} | {'Spearman rho':>12} | {'Kendall tau_b':>13} | {'Perm. p':>10} | {'Kruskal H':>9} | {'KW p':>10}")
    add("  " + "-" * 86)

    strat_stats = {}
    g_all_counts = collections.Counter(r["tekstityyp"] for r in rows_vtk)
    for g, cnt in g_all_counts.most_common():
        if cnt < 25:
            continue
        sub = [r for r in rows_vtk if r["tekstityyp"] == g]
        m = contingency_table(sub, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
        active_r = sum(1 for row in m if sum(row) > 0)
        active_c = sum(1 for j in range(3) if sum(m[i][j] for i in range(len(AGE_ORDER))) > 0)
        if active_r < 2 or active_c < 2:
            add(f"  {g:<14} | {cnt:>5} | {'konstantne':>12} | {'konstantne':>13} | {'-':>10} | {'-':>9} | {'-':>10}")
            continue
        ords = ordinal_stats(m, n_perm=5000, seed=42)
        kw = kruskal_wallis_from_table(m)
        strat_stats[g] = (cnt, ords, kw, m)
        add(f"  {g:<14} | {cnt:>5} | {ords['spearman_rho']:>+12.4f} | {ords['tau_b']:>+13.4f} | "
            f"{format_p(ords['p_perm']):>10} | {kw['H']:>9.2f} | {format_p(kw['p']):>10}")
    add("")
    essee_n, essee_ord, _, essee_m = strat_stats["essee"]
    essee_bc18 = 100.0 * (essee_m[0][1] + essee_m[0][2]) / sum(essee_m[0])
    essee_bc40 = 100.0 * (essee_m[2][1] + essee_m[2][2]) / sum(essee_m[2])
    isi_n, isi_ord, _, _ = strat_stats["isikiri"]
    amt_n, amt_ord, _, _ = strat_stats["amtkiri"]
    ymb_n, ymb_ord, _, _ = strat_stats["ymberjutustus"]
    har_n, har_ord, _, _ = strat_stats["harjutus"]
    vas_n, vas_ord, vas_kw, vas_m = strat_stats["vastkys"]
    add("Tähelepanek: kihistamisel ilmneb tugev heterogeensus (kolmikkoosmõju [VTK]):")
    add(f"  - Enamikus žanrites on noorematel kõrgem keeletase (negatiivne seos):")
    add(f"    * `essee` (N = {essee_n}): rho = {essee_ord['spearman_rho']:+.4f} (p = {format_p(essee_ord['p_perm'])}), "
        f"nt `kuni18` rühmas B+C = {essee_bc18:.1f}% vs `kuni40` {essee_bc40:.1f}%.")
    add(f"    * `isikiri` (N = {isi_n}): rho = {isi_ord['spearman_rho']:+.4f} (p = {format_p(isi_ord['p_perm'])}); "
        f"`amtkiri` (N = {amt_n}): rho = {amt_ord['spearman_rho']:+.4f} (p = {format_p(amt_ord['p_perm'])}); "
        f"`ymberjutustus` (N = {ymb_n}): rho = {ymb_ord['spearman_rho']:+.4f} (p = {format_p(ymb_ord['p_perm'])}).")
    add(f"  - Tüübis `harjutus` (N = {har_n}) on nõrk positiivne suund (rho = {har_ord['spearman_rho']:+.4f}, "
        f"p = {format_p(har_ord['p_perm'])}).")
    add(f"  - Tüübis `vastkys` (N = {vas_n}) puudub monotoonne trend (rho = {vas_ord['spearman_rho']:+.4f}, "
        f"p = {format_p(vas_ord['p_perm'])}), kuid Kruskal-Wallise test on tugevalt oluline "
        f"(H = {vas_kw['H']:.2f}, p = {format_p(vas_kw['p'])}), mis näitab mittemonotoonset vanuseprofiili.")
    add(f"  - `arvamuslugu` (N = {g_all_counts['arvamuslugu']}) on 100% C-tasemel ning "
        f"`referaat` (N = {g_all_counts['referaat']}) esineb täisvalimis ainult ühes vanuserühmas (`kuni26`).")
    add("")

    # ------------------------------------------------------------------------
    # 5. MULTINOOMNE LOGISTILINE REGRESSIOON (NEWTON-RAPHSON / IRLS)
    # ------------------------------------------------------------------------
    add("5. MULTINOOMNE LOGISTILINE REGRESSIOON (SIHTTUNNUS: KEELETASE A / B / C)")
    add("-" * 84)
    add("Et vältida täielikku eraldatust (`arvamuslugu` on 100% C-tasemel), sobitatakse")
    add("multinoomne logistiline regressioon õppijate alamvalimile (ilma `cYDRkpymb`-ta,")
    add("N = 3 453), kus harvad tüübid (< 50 rida: `referaat`, `ymberjutustus`, `batoo`)")
    add("on koondatud gruppi `muu_vaike`. Baaskategooriad: keeletase='A',")
    add("vanus='kuni26', tekstityyp='essee'.")
    add("")

    reg_genres_keep = ["essee", "vastkys", "muu", "isikiri", "harjutus", "amtkiri", "tolge", "analyys"]
    reg_genre_levels = reg_genres_keep + ["muu_vaike"]

    def build_design(subset: List[dict], use_age: bool, use_genre: bool):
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
            if key not in grouped:
                grouped[key] = [0, 0, 0]
            grouped[key][k_map[r["keeletase"][0]]] += 1

        design = [([float(k_el) for k_el in key], counts) for key, counts in grouped.items()]
        return design, names

    d_null, _ = build_design(rows_learners, False, False)
    d_age, _ = build_design(rows_learners, True, False)
    d_gen, _ = build_design(rows_learners, False, True)
    d_full, feat_names = build_design(rows_learners, True, True)

    m_null = fit_multinomial_logit(d_null)
    m_age = fit_multinomial_logit(d_age)
    m_gen = fit_multinomial_logit(d_gen)
    m_full = fit_multinomial_logit(d_full)

    n_reg = m_full["n"]
    lrt_full = 2.0 * (m_full["ll"] - m_null["ll"])
    df_full = m_full["n_params"] - m_null["n_params"]
    lrt_add_age = 2.0 * (m_full["ll"] - m_gen["ll"])
    df_add_age = m_full["n_params"] - m_gen["n_params"]
    lrt_add_gen = 2.0 * (m_full["ll"] - m_age["ll"])
    df_add_gen = m_full["n_params"] - m_age["n_params"]

    mcfadden_r2 = 1.0 - (m_full["ll"] / m_null["ll"])
    mcfadden_age_only = 1.0 - (m_age["ll"] / m_null["ll"])
    mcfadden_gen_only = 1.0 - (m_gen["ll"] / m_null["ll"])
    # Nagelkerke R^2
    cs_r2 = 1.0 - math.exp((2.0 / n_reg) * (m_null["ll"] - m_full["ll"]))
    cs_max = 1.0 - math.exp((2.0 / n_reg) * m_null["ll"])
    nagelkerke_r2 = cs_r2 / cs_max if cs_max > 0 else 0.0

    # Baasklassi täpsus (enamustase B)
    b_cnt = sum(1 for r in rows_learners if r["keeletase"][0] == "B")
    null_acc = b_cnt / n_reg

    add(f"  Konvergents: {m_full['converged']} (max |grad| = {m_full['max_grad']:.2e})")
    add(f"  Log-tõepära: nullmudel = {m_null['ll']:.2f} | ainult vanus = {m_age['ll']:.2f} | "
        f"ainult tüüp = {m_gen['ll']:.2f} | täismudel = {m_full['ll']:.2f}")
    add(f"  Kogu mudeli LRT nullmudeli vastu: chi^2 = {lrt_full:.2f} (df = {df_full}, p = {format_p(chi2_sf(lrt_full, df_full))})")
    add(f"  Tunnuse `vanus` lisaväärtus (kontrollides tüüpi):      Delta chi^2 = {lrt_add_age:.2f} (df = {df_add_age}, p = {format_p(chi2_sf(lrt_add_age, df_add_age))})")
    add(f"  Tunnuse `tekstityyp` lisaväärtus (kontrollides vanust): Delta chi^2 = {lrt_add_gen:.2f} (df = {df_add_gen}, p = {format_p(chi2_sf(lrt_add_gen, df_add_gen))})")
    add(f"  McFaddeni pseudo-R^2: ainult vanus = {mcfadden_age_only:.4f} | ainult tüüp = {mcfadden_gen_only:.4f} | täismudel = {mcfadden_r2:.4f}")
    add(f"  Nagelkerke pseudo-R^2 (täismudel) = {nagelkerke_r2:.4f}")
    add(f"  Klassifitseerimistäpsus: baasmudel = {100*null_acc:.1f}% | täismudel = {100*m_full['accuracy']:.1f}%")
    add("")

    p_dim = len(feat_names)
    for cls_idx, cls_name in [(0, "B vs A (baas)"), (1, "C vs A (baas)")]:
        add(f"  Koefitsiendid log-šanssidele {cls_name}:")
        add(f"  {'Tunnus':<22} | {'beta':>8} | {'SE':>7} | {'OR':>8} | {'95% CI (OR)':>19} | {'Wald z':>7} | {'p':>10}")
        add("  " + "-" * 92)
        off = cls_idx * p_dim
        for j, fname in enumerate(feat_names):
            b = m_full["beta"][off + j]
            se = m_full["se"][off + j]
            z = b / se if se > 0 else 0.0
            pv = two_sided_z_p(z)
            # Piira eksponeerimist loetavuse huvides
            or_val = math.exp(min(20.0, max(-20.0, b)))
            lo = math.exp(min(20.0, max(-20.0, b - 1.96 * se)))
            hi = math.exp(min(20.0, max(-20.0, b + 1.96 * se)))
            ci_str = f"[{lo:6.2f}, {hi:6.2f}]"
            add(f"  {fname:<22} | {b:>+8.3f} | {se:>7.3f} | {or_val:>8.3f} | {ci_str:>19} | {z:>+7.2f} | {format_p(pv):>10}")
        add("")

    # Lisa lühikontroll ilma emakeel='eesti'-ta
    rows_non_est_vk = [r for r in rows_vk if r["emakeel"] != "eesti"]
    mat_ne = contingency_table(rows_non_est_vk, "vanus", "keeletase", AGE_ORDER, BROAD_ORDER, lambda s: s[0])
    ord_ne = ordinal_stats(mat_ne, n_perm=5000, seed=42)
    st_ne = chi2_and_assoc(mat_ne)

    # ------------------------------------------------------------------------
    # 6. SÜNTEES JA PEAMISED JÄRELDUSED
    # ------------------------------------------------------------------------
    p_c_41_all = 100.0 * mat_vk_broad[3][2] / st_vk_broad["row_sums"][3]
    add("6. KOKKUVÕTVAD JÄRELDUSED")
    add("-" * 84)
    add("1) Kõik kolm tunnust on üksteisega statistiliselt väga tugevalt seotud (kõik paarikaupa")
    add("   chi^2 testid p < 1e-15), kuid seoste tugevus ja suund sõltuvad alamkorpustest.")
    add("2) Tugevaim ennustaja keeletasemele on `tekstityyp`:")
    add(f"   - Koguvalimis V_corr = {st_tk['cramer_v_corr']:.4f} (U(K|T) = {100*st_tk['u_y_given_x']:.1f}%), "
        f"õppijate alamvalimis V_corr = {st_tk_l['cramer_v_corr']:.4f} (U(K|T) = {100*st_tk_l['u_y_given_x']:.1f}%).")
    add(f"   - Multinoomses regressioonis selgitab ainult tekstitüüp McFaddeni R^2 = {mcfadden_gen_only:.4f}")
    add(f"     (vs ainult vanus {mcfadden_age_only:.4f}; koos {mcfadden_r2:.4f}, Nagelkerke R^2 = {nagelkerke_r2:.4f}).")
    add("   - Algajatele (A-tase) on tüüpilised `isikiri` (79.2% A), `harjutus` (77.4% A) ja `ymberjutustus` (63.9% A).")
    add("   - Kesktasemele (B-tase) on iseloomulikud `tolge` (71.2% B), `analyys` (57.1% B),")
    add("     `vastkys` (55.8% B), `amtkiri` (52.8% B) ja `essee` (49.3% B).")
    add("   - Kõrgtasemele (C-tase) on tüüpilised `arvamuslugu` (100% C, pea kõik C2),")
    add("     `referaat` (67.9% C) ja `analyys` (39.3% C).")
    add("3) Simpsoni paradoks `vanus` x `keeletase` seoses:")
    add(f"   - Koguvalimis (N = {st_vk_broad['n']}) on üldine monotoonne korrelatsioon nullilähedane")
    add(f"     (Spearmani rho = {ord_vk_broad['spearman_rho']:+.4f}, p = {format_p(ord_vk_broad['p_perm'])}), "
        f"kuid `41plus` rühmas on {p_c_41_all:.1f}% C-tasemel.")
    add("     Selle põhjustab alamkorpus `cYDRkpymb` (valdavalt eesti emakeelega autorite C2 arvamuslood).")
    add(f"   - Õppijate põhihulgas (ilma `cYDRkpymb`-ta, N = {st_vk_learn['n']}) on seos selgelt NEGATIIVNE")
    add(f"     (rho = {ord_vk_learn['spearman_rho']:+.4f}, p = {format_p(ord_vk_learn['p_perm'])}):")
    add(f"     sama kehtib ka eesti emakeelega autorite täielikul välistamisel paarikaupa valimis")
    add(f"     (N = {st_ne['n']}: chi^2 = {st_ne['chi2']:.2f}, rho = {ord_ne['spearman_rho']:+.4f}, p = {format_p(ord_ne['p_perm'])}).")
    add(f"     Õppijate seas on alla 18- ja 19–26-aastastel sagedamini B/C-tase,")
    add(f"     samas kui `kuni40` ({p_a_40:.1f}% A) ja `41plus` ({p_a_41:.1f}% A) rühmas on ülekaalus A-tase.")
    add("4) Kolmemõõtmeline log-lineaarne mudeldamine ja regressioon kinnitavad, et nii")
    add(f"   `vanus` (Delta G^2 = {ll_all['d_vk']:.2f} koguvalimis, {ll_learn['d_vk']:.2f} õppijatel; mõlemad p < 1e-11)")
    add(f"   kui `tekstityyp` (Delta G^2 = {ll_all['d_tk']:.2f} koguvalimis, {ll_learn['d_tk']:.2f} õppijatel; p < 1e-15)")
    add("   omavad sõltumatut seost keeletasemega ka üksteist kontrollides, ning lisaks")
    add(f"   esineb statistiliselt oluline kolmikkoosmõju [VTK] (G^2 = {ll_all['g2_3way']:.2f} / "
        f"{ll_learn['g2_3way']:.2f}, p < 1e-15) — vanuse seos keeletasemega on žanriti erinev.")

    report_text = "\n".join(lines) + "\n"
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(report_text)

    print(f"Raport edukalt kirjutatud faili: {REPORT_PATH}")
    print(f"Ridade arv raportis: {len(lines)}")


if __name__ == "__main__":
    main()
