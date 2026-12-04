/* Eestikeelse korpuse metaandmete (dokmeta.txt) interaktiivne uurija */
(function () {
  "use strict";

  const RAW = window.KORPUS_DATA;
  if (!RAW) {
    alert("Andmefail data.js ei laadinud!");
    return;
  }

  // Dekodeeri read mällu üks kord
  const COL_IDX = {};
  RAW.cols.forEach((c, i) => { COL_IDX[c] = i; });

  const RECORDS = RAW.records.map((rec) => {
    const obj = { n: rec[rec.length - 1] };
    for (let i = 0; i < RAW.cols.length; i++) {
      const col = RAW.cols[i];
      obj[col] = RAW.vocab[col][rec[i]];
    }
    return obj;
  });

  const AGE_VALID = ["kuni18", "kuni26", "kuni40", "41plus"];
  const AGE_LABELS = {
    kuni18: "kuni 18 a",
    kuni26: "19–26 a (kuni26)",
    kuni40: "27–40 a (kuni40)",
    "41plus": "41+ a",
    __NA__: "NA / puudub",
  };
  const AGE_TINY = {
    kuni18: "≤18",
    kuni26: "19–26",
    kuni40: "27–40",
    "41plus": "41+",
    __NA__: "NA",
  };

  const LEVEL_RAW_VALID = ["A", "A1", "A2", "B", "B1", "B2", "C", "C1", "C2"];
  const LEVEL_BROAD_VALID = ["A", "B", "C"];
  const LEVEL_COLORS = {
    A: "#e08e0b", A1: "#fbbf24", A2: "#d97706",
    B: "#2563eb", B1: "#60a5fa", B2: "#1d4ed8",
    C: "#059669", C1: "#34d399", C2: "#047857",
    __NA__: "#94a3b8",
  };

  const ALL_GENRES_SORTED = [
    "essee", "vastkys", "muu", "isikiri", "amtkiri", "harjutus",
    "arvamuslugu", "tolge", "analyys", "ymberjutustus", "referaat", "batoo", "trilumunud"
  ];

  const DEEP_CHARTS = [
    { file: "../joonised/01_tunnuste_jaotus_ja_puuduvad.svg", title: "1. Põhitunnuste jaotus ja andmete katvus", desc: "Kõigi 12 724 dokumendi ülevaade, puuduvate väärtuste osakaalud ning üld- vs alatasemete suhe." },
    { file: "../joonised/02_vanus_ja_keeletase_koond.svg", title: "2. Keeletasemete jaotus vanusegruppides", desc: "Koguvalimi 100% tulpdiagramm (N = 3 714), mis toob esile 41+ rühma C2-anomaalia." },
    { file: "../joonised/03_tekstityyp_ja_keeletase.svg", title: "3. Keeletasemete jaotus tekstitüüpides", desc: "Tugevaim seos andmestikus (V_corr = 0.471): žanrid järjestatuna keeletaseme keskmise astaku järgi." },
    { file: "../joonised/04_vanus_ja_tekstityyp_jaakide_maatriks.svg", title: "4. Vanuse ja tekstitüübi standardiseeritud jäägid (z)", desc: "Habermani jäägid näitavad, millised vanuse ja žanri paarid esinevad oodatust sagedamini või harvem." },
    { file: "../joonised/05_alatasemed_A1_C2_profiil.svg", title: "5. CEFR-alatasemete (A1–C2) koondumine", desc: "Täpsete alatasemete alamhulk (N = 824) ja selle tugev kallutatus." },
    { file: "../joonised/06_simpsoni_paradoks_korpus.svg", title: "6. Simpsoni paradoks: alamkorpuse `cYDRkpymb` mõju", desc: "Koguvalimi ja õppijate alamvalimi võrdlus: korpuse eemaldamisel pöördub seos negatiivseks." },
    { file: "../joonised/07_kolmikkoosmoju_zanri_kaupa.svg", title: "7. Kolmikkoosmõju [vanus × tekstitüüp × keeletase]", desc: "Vanuse ja keeletaseme seos 9 žanri sees eraldi (esile tõuseb mittemonotoonne `vastkys`)." },
    { file: "../joonised/08_multinoomne_mudel_ja_koondseosed.svg", title: "8. Multinoomne logistiline regressioon (OR ja R²)", desc: "Sõltumatud šansside suhted ja mudelite seletusjõu võrdlus (tekstitüüp vs vanus)." },
  ];

  // Rakenduse olek
  const state = {
    vanus: new Set(AGE_VALID),
    tekstityyp: new Set(ALL_GENRES_SORTED),
    keeletase: new Set(LEVEL_RAW_VALID),
    excludeCydr: false,
    nonEstL1: false,
    includeNA: false,
    tableSort: { col: "n", dir: -1 },
    tableSearch: "",
  };

  function isValid(v) {
    return v !== "" && v !== "NA" && v != null;
  }
  function normCat(v) {
    return isValid(v) ? v : "__NA__";
  }
  function broadLevel(v) {
    return isValid(v) ? v[0] : "__NA__";
  }
  function esc(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function fmtInt(x) {
    return Math.round(x).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  // ========================================================================
  // Statistilised ja matemaatilised abifunktsioonid (täpsed valemid JS-is)
  // ========================================================================
  function lgamma(z) {
    const p = [
      676.5203681218851, -1259.1392167224028, 771.32342877765313,
      -176.61502916214059, 12.507343278686905, -0.13857109526572012,
      9.9843695780195716e-6, 1.5056327351493116e-7
    ];
    if (z < 0.5) {
      return Math.log(Math.PI / Math.sin(Math.PI * z)) - lgamma(1 - z);
    }
    z -= 1;
    let x = 0.99999999999980993;
    for (let i = 0; i < p.length; i++) {
      x += p[i] / (z + i + 1);
    }
    const t = z + p.length - 0.5;
    return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(x);
  }

  function gammaPSeries(a, x) {
    if (x <= 0) return 0;
    let ap = a;
    let term = 1 / a;
    let sum = term;
    for (let i = 0; i < 400; i++) {
      ap += 1;
      term *= x / ap;
      sum += term;
      if (Math.abs(term) < Math.abs(sum) * 1e-14) break;
    }
    return sum * Math.exp(-x + a * Math.log(x) - lgamma(a));
  }

  function gammaQCf(a, x) {
    const tiny = 1e-300;
    let b = x + 1 - a;
    let c = 1 / tiny;
    let d = Math.abs(b) > tiny ? 1 / b : 1 / tiny;
    let h = d;
    for (let i = 1; i < 400; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b;
      if (Math.abs(d) < tiny) d = tiny;
      c = b + an / c;
      if (Math.abs(c) < tiny) c = tiny;
      d = 1 / d;
      const delta = d * c;
      h *= delta;
      if (Math.abs(delta - 1) < 1e-14) break;
    }
    return Math.exp(-x + a * Math.log(x) - lgamma(a)) * h;
  }

  function chi2Sf(x, df) {
    if (df <= 0 || Number.isNaN(x)) return NaN;
    if (x <= 0) return 1;
    const a = 0.5 * df;
    const xx = 0.5 * x;
    if (xx < a + 1) return Math.max(0, Math.min(1, 1 - gammaPSeries(a, xx)));
    return Math.max(0, Math.min(1, gammaQCf(a, xx)));
  }

  function fmtP(p) {
    if (Number.isNaN(p)) return "–";
    if (p < 1e-15) return "< 1e-15";
    if (p < 0.0001) return p.toExponential(2);
    return p.toFixed(5);
  }

  function analyzeMatrix(mat) {
    const r = mat.length;
    const c = r ? mat[0].length : 0;
    const rowSums = mat.map((row) => row.reduce((a, b) => a + b, 0));
    const colSums = Array.from({ length: c }, (_, j) => mat.reduce((a, row) => a + row[j], 0));
    const n = rowSums.reduce((a, b) => a + b, 0);

    let chi2 = 0;
    let g2 = 0;
    const expected = Array.from({ length: r }, () => Array(c).fill(0));
    const adjRes = Array.from({ length: r }, () => Array(c).fill(0));

    for (let i = 0; i < r; i++) {
      for (let j = 0; j < c; j++) {
        const obs = mat[i][j];
        const exp = n > 0 ? (rowSums[i] * colSums[j]) / n : 0;
        expected[i][j] = exp;
        if (exp > 0) {
          chi2 += ((obs - exp) ** 2) / exp;
          const denom = exp * (1 - rowSums[i] / n) * (1 - colSums[j] / n);
          if (denom > 0) adjRes[i][j] = (obs - exp) / Math.sqrt(denom);
          if (obs > 0) g2 += 2 * obs * Math.log(obs / exp);
        }
      }
    }

    const df = (r - 1) * (c - 1);
    const pChi2 = chi2Sf(chi2, df);
    const minDim = Math.min(r - 1, c - 1);
    const cramerV = n > 0 && minDim > 0 ? Math.sqrt((chi2 / n) / minDim) : 0;
    let cramerVCorr = 0;
    if (n > 1 && minDim > 0) {
      const phi2c = Math.max(0, chi2 / n - ((r - 1) * (c - 1)) / (n - 1));
      const rc = r - ((r - 1) ** 2) / (n - 1);
      const cc = c - ((c - 1) ** 2) / (n - 1);
      const denomC = Math.min(rc - 1, cc - 1);
      cramerVCorr = denomC > 0 ? Math.sqrt(phi2c / denomC) : 0;
    }

    let hX = 0, hY = 0, hXY = 0;
    for (const rs of rowSums) if (rs > 0) hX -= (rs / n) * Math.log2(rs / n);
    for (const cs of colSums) if (cs > 0) hY -= (cs / n) * Math.log2(cs / n);
    for (let i = 0; i < r; i++) {
      for (let j = 0; j < c; j++) {
        if (mat[i][j] > 0) hXY -= (mat[i][j] / n) * Math.log2(mat[i][j] / n);
      }
    }
    const mi = Math.max(0, hX + hY - hXY);
    const uYGivenX = hY > 0 ? mi / hY : 0;

    return { n, r, c, df, chi2, g2, pChi2, cramerV, cramerVCorr, expected, adjRes, rowSums, colSums, mi, uYGivenX };
  }

  function ordinalAndKruskal(mat) {
    const r = mat.length;
    const c = r ? mat[0].length : 0;
    const rowSums = mat.map((row) => row.reduce((a, b) => a + b, 0));
    const colSums = Array.from({ length: c }, (_, j) => mat.reduce((a, row) => a + row[j], 0));
    const n = rowSums.reduce((a, b) => a + b, 0);
    if (n < 3 || r < 2 || c < 2) return null;

    let cum = 0;
    const rowRanks = rowSums.map((rs) => { const mr = cum + 0.5 * (rs + 1); cum += rs; return mr; });
    cum = 0;
    const colRanks = colSums.map((cs) => { const mr = cum + 0.5 * (cs + 1); cum += cs; return mr; });
    const meanR = 0.5 * (n + 1);

    let cov = 0, varR = 0, varC = 0;
    for (let i = 0; i < r; i++) {
      const dr = rowRanks[i] - meanR;
      varR += rowSums[i] * dr * dr;
      for (let j = 0; j < c; j++) {
        if (mat[i][j]) cov += mat[i][j] * dr * (colRanks[j] - meanR);
      }
    }
    for (let j = 0; j < c; j++) {
      const dc = colRanks[j] - meanR;
      varC += colSums[j] * dc * dc;
    }
    const rho = varR > 0 && varC > 0 ? cov / Math.sqrt(varR * varC) : 0;

    let pConc = 0, qDisc = 0;
    for (let i1 = 0; i1 < r; i1++) {
      for (let j1 = 0; j1 < c; j1++) {
        const o1 = mat[i1][j1];
        if (!o1) continue;
        for (let i2 = i1 + 1; i2 < r; i2++) {
          for (let j2 = 0; j2 < c; j2++) {
            const o2 = mat[i2][j2];
            if (!o2) continue;
            if (j2 > j1) pConc += o1 * o2;
            else if (j2 < j1) qDisc += o1 * o2;
          }
        }
      }
    }
    const totPairs = (n * (n - 1)) / 2;
    const tx = rowSums.reduce((a, rs) => a + (rs * (rs - 1)) / 2, 0);
    const ty = colSums.reduce((a, cs) => a + (cs * (cs - 1)) / 2, 0);
    const denomTb = Math.sqrt((totPairs - tx) * (totPairs - ty));
    const tauB = denomTb > 0 ? (pConc - qDisc) / denomTb : 0;

    // Kruskal-Wallis rühmade (read) lõikes järjestatud veergudel
    let sumSqN = 0;
    for (let i = 0; i < r; i++) {
      if (rowSums[i] > 0) {
        const rsSum = mat[i].reduce((a, cnt, j) => a + cnt * colRanks[j], 0);
        sumSqN += (rsSum ** 2) / rowSums[i];
      }
    }
    const hRaw = (12 / (n * (n + 1))) * sumSqN - 3 * (n + 1);
    const tieTerm = colSums.reduce((a, cs) => a + (cs ** 3 - cs), 0);
    const tieCorr = 1 - tieTerm / (n ** 3 - n);
    const kwH = tieCorr > 0 ? hRaw / tieCorr : 0;
    const kwP = chi2Sf(kwH, r - 1);
    const eps2 = n > 1 ? kwH / (n - 1) : 0;

    return { rho, tauB, kwH, kwP, eps2 };
  }

  // ========================================================================
  // Filtri nuppude ehitamine (koos kogu- ja arvestatavate loenduritega)
  // ========================================================================
  const TOTAL_COUNTS = { vanus: {}, tekstityyp: {}, keeletase: {} };
  for (const r of RECORDS) {
    const v = normCat(r.vanus);
    const t = normCat(r.tekstityyp);
    const k = normCat(r.keeletase);
    TOTAL_COUNTS.vanus[v] = (TOTAL_COUNTS.vanus[v] || 0) + r.n;
    TOTAL_COUNTS.tekstityyp[t] = (TOTAL_COUNTS.tekstityyp[t] || 0) + r.n;
    TOTAL_COUNTS.keeletase[k] = (TOTAL_COUNTS.keeletase[k] || 0) + r.n;
  }

  function computeOtherFilterCounts() {
    const avail = { vanus: {}, tekstityyp: {}, keeletase: {} };
    for (const r of RECORDS) {
      if (state.excludeCydr && r.korpus === "cYDRkpymb") continue;
      if (state.nonEstL1 && r.emakeel === "eesti") continue;
      const v = normCat(r.vanus);
      const t = normCat(r.tekstityyp);
      const k = normCat(r.keeletase);
      const okV = state.vanus.has(v);
      const okT = state.tekstityyp.has(t);
      const okK = state.keeletase.has(k);
      if (okT && okK) avail.vanus[v] = (avail.vanus[v] || 0) + r.n;
      if (okV && okK) avail.tekstityyp[t] = (avail.tekstityyp[t] || 0) + r.n;
      if (okV && okT) avail.keeletase[k] = (avail.keeletase[k] || 0) + r.n;
    }
    return avail;
  }

  function buildFilterUI() {
    function makePill(group, val, label, extraClass = "") {
      const tot = TOTAL_COUNTS[group][val] || 0;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "pill-btn" + (extraClass ? " " + extraClass : "");
      btn.dataset.group = group;
      btn.dataset.val = val;
      btn.innerHTML = `<span class="pill-lbl">${esc(label)}</span><span class="pill-cnt"><span class="cnt-avail">0</span><span class="cnt-sep">/</span><span class="cnt-tot">${fmtInt(tot)}</span></span>`;
      btn.addEventListener("click", () => toggleFilterVal(group, val));
      return btn;
    }

    const vHost = document.getElementById("filter-vanus");
    [...AGE_VALID, "__NA__"].forEach((v) => {
      vHost.appendChild(makePill("vanus", v, AGE_LABELS[v] || v));
    });

    const kHost = document.getElementById("filter-keeletase");
    [...LEVEL_RAW_VALID, "__NA__"].forEach((k) => {
      const lbl = k === "__NA__" ? "NA / puudub" : k;
      const extra = k !== "__NA__" ? `lvl-${k[0]}` : "";
      kHost.appendChild(makePill("keeletase", k, lbl, extra));
    });

    const tHost = document.getElementById("filter-tekstityyp");
    [...ALL_GENRES_SORTED, "__NA__"].forEach((t) => {
      const lbl = t === "__NA__" ? "NA / puudub" : t;
      tHost.appendChild(makePill("tekstityyp", t, lbl));
    });

    // Kõik / tühjenda nupud
    document.querySelectorAll(".link-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const grp = btn.dataset.group;
        const act = btn.dataset.action;
        state[grp].clear();
        if (act === "all") {
          const base = grp === "vanus" ? AGE_VALID : (grp === "keeletase" ? LEVEL_RAW_VALID : ALL_GENRES_SORTED);
          base.forEach((x) => state[grp].add(x));
          if (state.includeNA) state[grp].add("__NA__");
        }
        clearActivePreset();
        syncAndRender();
      });
    });

    // Broad A / B / C kiirvalikud
    document.querySelectorAll(".broad-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const b = btn.dataset.broad;
        const groupCodes = LEVEL_RAW_VALID.filter((lv) => lv[0] === b);
        const allSelected = groupCodes.every((lv) => state.keeletase.has(lv));
        if (allSelected) groupCodes.forEach((lv) => state.keeletase.delete(lv));
        else groupCodes.forEach((lv) => state.keeletase.add(lv));
        clearActivePreset();
        syncAndRender();
      });
    });

    // Globaalsed lülitid
    document.getElementById("chkExcludeCydr").addEventListener("change", (e) => {
      state.excludeCydr = e.target.checked;
      clearActivePreset();
      syncAndRender();
    });
    document.getElementById("chkNonEstL1").addEventListener("change", (e) => {
      state.nonEstL1 = e.target.checked;
      clearActivePreset();
      syncAndRender();
    });
    document.getElementById("chkIncludeNA").addEventListener("change", (e) => {
      state.includeNA = e.target.checked;
      ["vanus", "tekstityyp", "keeletase"].forEach((grp) => {
        if (state.includeNA) state[grp].add("__NA__");
        else state[grp].delete("__NA__");
      });
      clearActivePreset();
      syncAndRender();
    });

    // Presettide nupud
    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
    });

    // Tabid
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
      });
    });

    // Graafikute ja tabelite juhtnupud
    ["selAgeLevelMode", "selAgeLevelGran", "chkCompareLearners", "selGenreMode", "selHeatmapMetric", "selMatrixDisplay"].forEach((id) => {
      document.getElementById(id).addEventListener("change", renderCurrent);
    });
    document.getElementById("txtTableSearch").addEventListener("input", (e) => {
      state.tableSearch = e.target.value.trim().toLowerCase();
      renderTableOnly();
    });
    document.querySelectorAll("#dataTable th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.sort;
        if (state.tableSort.col === col) state.tableSort.dir *= -1;
        else {
          state.tableSort.col = col;
          state.tableSort.dir = col === "n" ? -1 : 1;
        }
        renderTableOnly();
      });
    });
    document.getElementById("btnExportCsv").addEventListener("click", exportCsv);
    document.getElementById("btnResetEmpty").addEventListener("click", () => applyPreset("valid_vtk"));
  }

  function clearActivePreset() {
    document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
  }

  function applyPreset(name) {
    clearActivePreset();
    const btn = document.querySelector(`.preset-btn[data-preset="${name}"]`);
    if (btn) btn.classList.add("active");

    state.vanus = new Set(AGE_VALID);
    state.tekstityyp = new Set(ALL_GENRES_SORTED);
    state.keeletase = new Set(LEVEL_RAW_VALID);
    state.excludeCydr = false;
    state.nonEstL1 = false;
    state.includeNA = false;

    if (name === "learners") {
      state.excludeCydr = true;
    } else if (name === "all_with_na") {
      state.includeNA = true;
      state.vanus.add("__NA__");
      state.tekstityyp.add("__NA__");
      state.keeletase.add("__NA__");
    } else if (name === "essays") {
      state.tekstityyp = new Set(["essee"]);
    } else if (name === "older_learners") {
      state.vanus = new Set(["kuni40", "41plus"]);
      state.excludeCydr = true;
    }
    syncAndRender();
  }

  function toggleFilterVal(group, val) {
    if (state[group].has(val)) state[group].delete(val);
    else state[group].add(val);
    if (val === "__NA__") {
      state.includeNA = state.vanus.has("__NA__") || state.tekstityyp.has("__NA__") || state.keeletase.has("__NA__");
    }
    clearActivePreset();
    syncAndRender();
  }

  function syncFilterUI() {
    document.getElementById("chkExcludeCydr").checked = state.excludeCydr;
    document.getElementById("chkNonEstL1").checked = state.nonEstL1;
    document.getElementById("chkIncludeNA").checked = state.includeNA;

    const availCounts = computeOtherFilterCounts();
    document.querySelectorAll(".pill-btn").forEach((btn) => {
      const grp = btn.dataset.group;
      const val = btn.dataset.val;
      const isActive = state[grp].has(val);
      const avail = availCounts[grp][val] || 0;
      const tot = TOTAL_COUNTS[grp][val] || 0;

      btn.classList.toggle("active", isActive);
      btn.classList.toggle("zero", avail === 0);

      const availEl = btn.querySelector(".cnt-avail");
      if (availEl) availEl.textContent = fmtInt(avail);

      btn.title = isActive
        ? `Valitud. Muude aktiivsete filtritega arvestatakse ${fmtInt(avail)} dokumenti (kokku andmestikus ${fmtInt(tot)}).`
        : `Valimata. Muude aktiivsete filtritega sobiks ${fmtInt(avail)} dokumenti (kokku andmestikus ${fmtInt(tot)}).`;
    });
  }

  function getFilteredRecords(overrideExcludeCydr = null) {
    const exCydr = overrideExcludeCydr !== null ? overrideExcludeCydr : state.excludeCydr;
    return RECORDS.filter((r) => {
      if (exCydr && r.korpus === "cYDRkpymb") return false;
      if (state.nonEstL1 && r.emakeel === "eesti") return false;
      if (!state.vanus.has(normCat(r.vanus))) return false;
      if (!state.tekstityyp.has(normCat(r.tekstityyp))) return false;
      if (!state.keeletase.has(normCat(r.keeletase))) return false;
      return true;
    });
  }

  // ========================================================================
  // SVG jooniste renderdamine
  // ========================================================================
  function svgWrap(w, h, inner) {
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}">${inner}</svg>`;
  }

  function renderChartAgeLevel(filtered) {
    const mode = document.getElementById("selAgeLevelMode").value;
    const gran = document.getElementById("selAgeLevelGran").value;
    const ages = [...AGE_VALID, "__NA__"].filter((a) => state.vanus.has(a));
    const levels = gran === "broad"
      ? [...LEVEL_BROAD_VALID, "__NA__"].filter((b) => filtered.some((r) => broadLevel(r.keeletase) === b))
      : [...LEVEL_RAW_VALID, "__NA__"].filter((lv) => filtered.some((r) => normCat(r.keeletase) === lv));

    const host = document.getElementById("chartAgeLevel");
    const sub = document.getElementById("subChartAgeLevel");
    const activeAges = ages.filter((a) => filtered.some((r) => normCat(r.vanus) === a));

    if (!activeAges.length || !levels.length) {
      sub.textContent = "Joonise kuvamiseks pole piisavalt andmeid.";
      host.innerHTML = "";
      return;
    }

    const mat = activeAges.map((a) => {
      const subRows = filtered.filter((r) => normCat(r.vanus) === a);
      return levels.map((lv) => subRows.reduce((s, r) => s + ((gran === "broad" ? broadLevel(r.keeletase) : normCat(r.keeletase)) === lv ? r.n : 0), 0));
    });
    const rowSums = mat.map((row) => row.reduce((a, b) => a + b, 0));
    const maxRow = Math.max(...rowSums);
    const totalN = rowSums.reduce((a, b) => a + b, 0);
    sub.textContent = `N = ${fmtInt(totalN)} · Vanusegruppe: ${activeAges.length} · Keeletasemeid: ${levels.length}`;

    const w = 620, h = 110 + activeAges.length * 52;
    let out = "";
    // Legend
    let lx = 145, ly = 16;
    levels.forEach((lv) => {
      const lbl = lv === "__NA__" ? "NA" : lv;
      out += `<rect x="${lx}" y="${ly}" width="12" height="12" rx="2" fill="${LEVEL_COLORS[lv]}"/>`;
      out += `<text x="${lx + 16}" y="${ly + 10}" font-size="11.5" font-weight="600" fill="#0f172a">${esc(lbl)}</text>`;
      lx += lbl.length > 2 ? 48 : 38;
      if (lx > 560) { lx = 145; ly += 18; }
    });

    const x0 = 145, y0 = ly + 26, pw = 445, rowH = 44;
    const ticks = mode === "pct" ? [0, 25, 50, 75, 100] : [0, Math.round(maxRow * 0.5), maxRow];
    ticks.forEach((tk) => {
      const tx = x0 + (mode === "pct" ? (tk / 100) * pw : (maxRow > 0 ? (tk / maxRow) * pw : 0));
      out += `<line x1="${tx.toFixed(1)}" y1="${y0}" x2="${tx.toFixed(1)}" y2="${y0 + activeAges.length * rowH}" stroke="#e2e8f0" stroke-dasharray="3,3"/>`;
      out += `<text x="${tx.toFixed(1)}" y="${y0 + activeAges.length * rowH + 16}" font-size="10.5" fill="#64748b" text-anchor="middle">${mode === "pct" ? tk + "%" : fmtInt(tk)}</text>`;
    });

    activeAges.forEach((ag, i) => {
      const rs = rowSums[i];
      const ry = y0 + i * rowH + 6;
      const bh = rowH - 12;
      out += `<text x="${x0 - 10}" y="${ry + bh / 2 - 1}" font-size="12" font-weight="700" fill="#0f172a" text-anchor="end">${esc(AGE_TINY[ag] || ag)}</text>`;
      out += `<text x="${x0 - 10}" y="${ry + bh / 2 + 12}" font-size="10" fill="#64748b" text-anchor="end">n=${fmtInt(rs)}</text>`;
      let cx = x0;
      levels.forEach((lv, j) => {
        const cnt = mat[i][j];
        if (!cnt) return;
        const frac = cnt / rs;
        const segW = mode === "pct" ? frac * pw : (maxRow > 0 ? (cnt / maxRow) * pw : 0);
        const lbl = lv === "__NA__" ? "NA" : lv;
        const tip = `${AGE_LABELS[ag] || ag} · tase ${lbl}: ${fmtInt(cnt)} (${(100 * frac).toFixed(1)}%)`;
        out += `<rect class="tip-target" data-tip="${esc(tip)}" x="${cx.toFixed(1)}" y="${ry.toFixed(1)}" width="${Math.max(1.5, segW).toFixed(1)}" height="${bh}" fill="${LEVEL_COLORS[lv]}" stroke="#fff" stroke-width="1"/>`;
        if (segW >= 36) {
          out += `<text x="${(cx + segW / 2).toFixed(1)}" y="${(ry + bh / 2 + 4).toFixed(1)}" font-size="10.5" font-weight="700" fill="#fff" text-anchor="middle" pointer-events="none">${(100 * frac).toFixed(0)}%</text>`;
        }
        cx += segW;
      });
    });

    host.innerHTML = svgWrap(w, h, out);
  }

  function renderChartTrend(filtered) {
    const compare = document.getElementById("chkCompareLearners").checked;
    const host = document.getElementById("chartTrend");
    const sub = document.getElementById("subChartTrend");

    const ages = AGE_VALID.filter((a) => filtered.some((r) => r.vanus === a));
    if (ages.length < 2) {
      sub.textContent = "Trendijoone kuvamiseks vali vähemalt 2 kehtivat vanuserühma.";
      host.innerHTML = "";
      return;
    }

    const filteredLearners = compare && !state.excludeCydr
      ? getFilteredRecords(true)
      : null;

    const w = 620, h = 300;
    const x0 = 54, y0 = 42, gw = 530, gh = 200;
    let out = "";

    // Legend
    const series = [
      { key: "A", lbl: "Algtase A (%)", col: LEVEL_COLORS.A },
      { key: "B", lbl: "Kesktase B (%)", col: LEVEL_COLORS.B },
      { key: "C", lbl: "Kõrgtase C (%)", col: LEVEL_COLORS.C },
    ];
    series.forEach((s, idx) => {
      const lx = 54 + idx * 140;
      out += `<line x1="${lx}" y1="16" x2="${lx + 18}" y2="16" stroke="${s.col}" stroke-width="3"/>`;
      out += `<text x="${lx + 24}" y="20" font-size="11.5" font-weight="600" fill="${s.col}">${s.lbl}</text>`;
    });
    if (filteredLearners) {
      out += `<line x1="474" y1="16" x2="494" y2="16" stroke="#64748b" stroke-width="2" stroke-dasharray="4,3"/>`;
      out += `<text x="500" y="20" font-size="10.5" fill="#475569">ilma cYDRkpymb</text>`;
    }

    [0, 25, 50, 75, 100].forEach((pct) => {
      const yy = y0 + gh - (pct / 100) * gh;
      out += `<line x1="${x0}" y1="${yy.toFixed(1)}" x2="${x0 + gw}" y2="${yy.toFixed(1)}" stroke="#e2e8f0"/>`;
      out += `<text x="${x0 - 8}" y="${yy + 4}" font-size="10.5" fill="#64748b" text-anchor="end">${pct}%</text>`;
    });

    const xs = ages.map((_, i) => x0 + ((i + 0.5) / ages.length) * gw);
    ages.forEach((ag, i) => {
      const subRows = filtered.filter((r) => r.vanus === ag && isValid(r.keeletase));
      const nAg = subRows.reduce((s, r) => s + r.n, 0);
      out += `<text x="${xs[i].toFixed(1)}" y="${y0 + gh + 20}" font-size="11.5" font-weight="700" fill="#0f172a" text-anchor="middle">${AGE_TINY[ag]}</text>`;
      out += `<text x="${xs[i].toFixed(1)}" y="${y0 + gh + 34}" font-size="10" fill="#64748b" text-anchor="middle">n=${fmtInt(nAg)}</text>`;
    });

    function drawLines(rowsSet, dashed) {
      series.forEach((s) => {
        const pts = [];
        ages.forEach((ag, i) => {
          const subRows = rowsSet.filter((r) => r.vanus === ag && isValid(r.keeletase));
          const tot = subRows.reduce((acc, r) => acc + r.n, 0);
          if (tot > 0) {
            const cnt = subRows.filter((r) => broadLevel(r.keeletase) === s.key).reduce((acc, r) => acc + r.n, 0);
            const pct = (100 * cnt) / tot;
            pts.push({ x: xs[i], y: y0 + gh - (pct / 100) * gh, pct, cnt, tot, ag });
          }
        });
        if (pts.length >= 2) {
          const d = pts.map((pt, k) => `${k === 0 ? "M" : "L"}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(" ");
          out += `<path d="${d}" fill="none" stroke="${s.col}" stroke-width="${dashed ? 2 : 3}" ${dashed ? 'stroke-dasharray="5,4" opacity="0.55"' : ""}/>`;
        }
        if (!dashed) {
          pts.forEach((pt) => {
            const tip = `${AGE_LABELS[pt.ag]} · ${s.key}: ${pt.pct.toFixed(1)}% (${fmtInt(pt.cnt)}/${fmtInt(pt.tot)})`;
            out += `<circle class="tip-target" data-tip="${esc(tip)}" cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="4.8" fill="${s.col}" stroke="#fff" stroke-width="1.5"/>`;
            out += `<text x="${pt.x.toFixed(1)}" y="${(pt.y - 8).toFixed(1)}" font-size="10" font-weight="700" fill="${s.col}" text-anchor="middle" pointer-events="none">${pt.pct.toFixed(0)}%</text>`;
          });
        }
      });
    }

    if (filteredLearners) drawLines(filteredLearners, true);
    drawLines(filtered, false);

    sub.textContent = filteredLearners
      ? "Pidevjoon = valitud andmed; punktiir = ilma `cYDRkpymb`-ta (Simpsoni paradoksi kontroll)"
      : "Valitud alamhulga A/B/C osakaalud vanuserühmade lõikes";
    host.innerHTML = svgWrap(w, h, out);
  }

  function renderChartGenreLevel(filtered) {
    const mode = document.getElementById("selGenreMode").value;
    const host = document.getElementById("chartGenreLevel");
    const sub = document.getElementById("subChartGenreLevel");

    const activeGenres = [...ALL_GENRES_SORTED, "__NA__"].filter((g) => filtered.some((r) => normCat(r.tekstityyp) === g));
    if (!activeGenres.length) {
      sub.textContent = "Ükski tekstitüüp ei vasta valikule.";
      host.innerHTML = "";
      return;
    }

    const levels = [...LEVEL_BROAD_VALID, "__NA__"].filter((b) => filtered.some((r) => broadLevel(r.keeletase) === b));
    const rowsData = activeGenres.map((g) => {
      const subR = filtered.filter((r) => normCat(r.tekstityyp) === g);
      const tot = subR.reduce((s, r) => s + r.n, 0);
      const counts = levels.map((b) => subR.filter((r) => broadLevel(r.keeletase) === b).reduce((s, r) => s + r.n, 0));
      // Sorteerimisskoor C-taseme suunas
      const cIdx = levels.indexOf("C"), aIdx = levels.indexOf("A");
      const score = tot > 0 ? ((cIdx >= 0 ? counts[cIdx] : 0) - (aIdx >= 0 ? counts[aIdx] : 0)) / tot : 0;
      return { g, tot, counts, score };
    }).sort((x, y) => mode === "count" ? y.tot - x.tot : y.score - x.score);

    const maxTot = Math.max(...rowsData.map((d) => d.tot));
    const w = 1040, rowH = 34, y0 = 42, h = y0 + rowsData.length * rowH + 34;
    const x0 = 140, pw = mode === "pct" ? 640 : 810;
    let out = "";

    let lx = x0;
    levels.forEach((b) => {
      const lbl = b === "__NA__" ? "NA" : `Tase ${b}`;
      out += `<rect x="${lx}" y="12" width="12" height="12" rx="2" fill="${LEVEL_COLORS[b]}"/>`;
      out += `<text x="${lx + 17}" y="22" font-size="11.5" font-weight="600" fill="#0f172a">${lbl}</text>`;
      lx += 90;
    });
    if (mode === "pct") {
      out += `<text x="815" y="22" font-size="11.5" font-weight="700" fill="#475569">Dokumentide arv (n)</text>`;
    }

    rowsData.forEach((d, i) => {
      const ry = y0 + i * rowH + 4;
      const bh = rowH - 8;
      const lbl = d.g === "__NA__" ? "NA / puudub" : d.g;
      out += `<text x="${x0 - 10}" y="${ry + bh / 2 + 4}" font-size="12" font-weight="700" fill="#0f172a" text-anchor="end">${esc(lbl)}</text>`;

      let cx = x0;
      levels.forEach((b, j) => {
        const cnt = d.counts[j];
        if (!cnt) return;
        const frac = cnt / d.tot;
        const segW = mode === "pct" ? frac * pw : (maxTot > 0 ? (cnt / maxTot) * pw : 0);
        const tip = `${lbl} · ${b === "__NA__" ? "NA" : "tase " + b}: ${fmtInt(cnt)} (${(100 * frac).toFixed(1)}%)`;
        out += `<rect class="tip-target" data-tip="${esc(tip)}" x="${cx.toFixed(1)}" y="${ry.toFixed(1)}" width="${Math.max(1.5, segW).toFixed(1)}" height="${bh}" fill="${LEVEL_COLORS[b]}" stroke="#fff" stroke-width="1"/>`;
        if (segW >= 34) {
          out += `<text x="${(cx + segW / 2).toFixed(1)}" y="${(ry + bh / 2 + 4).toFixed(1)}" font-size="10.5" font-weight="700" fill="#fff" text-anchor="middle" pointer-events="none">${(100 * frac).toFixed(0)}%</text>`;
        }
        cx += segW;
      });

      if (mode === "pct") {
        const nx = 815, nw = 155;
        const nLen = maxTot > 0 ? Math.max(2, (d.tot / maxTot) * nw) : 0;
        out += `<rect x="${nx}" y="${ry + 4}" width="${nLen.toFixed(1)}" height="${bh - 8}" rx="3" fill="#64748b"/>`;
        out += `<text x="${nx + nLen + 6}" y="${ry + bh / 2 + 4}" font-size="11" font-weight="600" fill="#0f172a">${fmtInt(d.tot)}</text>`;
      } else {
        out += `<text x="${cx + 6}" y="${ry + bh / 2 + 4}" font-size="11" font-weight="600" fill="#0f172a">${fmtInt(d.tot)}</text>`;
      }
    });

    sub.textContent = `${rowsData.length} aktiivset tekstitüüpi · ${mode === "pct" ? "järjestatud C-taseme osakaalu suunas" : "järjestatud mahu järgi"}`;
    host.innerHTML = svgWrap(w, h, out);
  }

  function renderChartAgeGenre(filtered) {
    const metric = document.getElementById("selHeatmapMetric").value;
    const host = document.getElementById("chartAgeGenre");
    const sub = document.getElementById("subChartAgeGenre");

    const ages = [...AGE_VALID, "__NA__"].filter((a) => filtered.some((r) => normCat(r.vanus) === a));
    const genres = [...ALL_GENRES_SORTED, "__NA__"].filter((g) => filtered.some((r) => normCat(r.tekstityyp) === g));
    if (!ages.length || !genres.length) {
      sub.textContent = "Maatriksi kuvamiseks puuduvad aktiivsed kategooriad.";
      host.innerHTML = "";
      return;
    }

    // Read = tekstitüübid, veerud = vanus
    const mat = genres.map((g) => ages.map((a) =>
      filtered.filter((r) => normCat(r.tekstityyp) === g && normCat(r.vanus) === a).reduce((s, r) => s + r.n, 0)
    ));
    const st = analyzeMatrix(mat);
    const maxCnt = Math.max(...mat.flat());

    const cw = Math.min(200, Math.floor(760 / ages.length)), ch = 34;
    const x0 = 155, y0 = 44;
    const w = x0 + ages.length * cw + 30;
    const h = y0 + genres.length * ch + 20;
    let out = "";

    ages.forEach((ag, j) => {
      const cx = x0 + j * cw + cw / 2;
      out += `<text x="${cx}" y="18" font-size="12" font-weight="700" fill="#0f172a" text-anchor="middle">${esc(AGE_TINY[ag] || ag)}</text>`;
      out += `<text x="${cx}" y="33" font-size="10.5" fill="#64748b" text-anchor="middle">n=${fmtInt(st.colSums[j])}</text>`;
    });

    function lerpCol(c1, c2, t) {
      const k = Math.max(0, Math.min(1, t));
      const r = Math.round(c1[0] + (c2[0] - c1[0]) * k);
      const g = Math.round(c1[1] + (c2[1] - c1[1]) * k);
      const b = Math.round(c1[2] + (c2[2] - c1[2]) * k);
      return `rgb(${r},${g},${b})`;
    }

    genres.forEach((g, i) => {
      const ry = y0 + i * ch;
      const gLbl = g === "__NA__" ? "NA / puudub" : g;
      out += `<text x="${x0 - 10}" y="${ry + ch / 2 + 4}" font-size="11.5" font-weight="700" fill="#0f172a" text-anchor="end">${esc(gLbl)} (${fmtInt(st.rowSums[i])})</text>`;

      ages.forEach((ag, j) => {
        const obs = mat[i][j];
        const colSum = st.colSums[j];
        const pct = colSum > 0 ? (100 * obs) / colSum : 0;
        const z = st.adjRes[i][j];

        let fill = "#f8fafc", darkText = true, label = "";
        if (metric === "z") {
          const t = Math.min(1, Math.abs(z) / 8);
          fill = lerpCol([248, 250, 252], z >= 0 ? [220, 38, 38] : [29, 78, 216], t);
          darkText = t <= 0.52;
          label = ages.length > 1 && genres.length > 1 ? `z=${z >= 0 ? "+" : ""}${z.toFixed(1)} (${obs})` : `${obs}`;
        } else if (metric === "pct") {
          const t = Math.min(1, pct / 60);
          fill = lerpCol([248, 250, 252], [37, 99, 235], t);
          darkText = t <= 0.55;
          label = `${pct.toFixed(1)}% (${obs})`;
        } else {
          const t = maxCnt > 0 ? Math.sqrt(obs / maxCnt) : 0;
          fill = lerpCol([248, 250, 252], [5, 150, 105], t);
          darkText = t <= 0.58;
          label = fmtInt(obs);
        }

        const cx = x0 + j * cw;
        const tip = `${gLbl} × ${AGE_LABELS[ag] || ag}: n=${fmtInt(obs)}, vanuserühmas ${pct.toFixed(1)}%, oodatav ${st.expected[i][j].toFixed(1)}, z=${z.toFixed(2)}`;
        out += `<rect class="tip-target" data-tip="${esc(tip)}" x="${cx}" y="${ry}" width="${cw - 2}" height="${ch - 2}" rx="4" fill="${fill}" stroke="#e2e8f0"/>`;
        out += `<text x="${cx + (cw - 2) / 2}" y="${ry + ch / 2 + 4}" font-size="11" font-weight="600" fill="${darkText ? "#0f172a" : "#ffffff"}" text-anchor="middle" pointer-events="none">${esc(label)}</text>`;
      });
    });

    sub.textContent = ages.length >= 2 && genres.length >= 2
      ? `chi^2 = ${st.chi2.toFixed(1)} (df = ${st.df}, p = ${fmtP(st.pChi2)}), Craméri V_corr = ${st.cramerVCorr.toFixed(3)}`
      : "Valitud vaid 1 kategooria ühes dimensioonis — kuvatakse sagedused.";
    host.innerHTML = svgWrap(w, h, out);
  }

  function renderBackgroundProfile(filtered) {
    const host = document.getElementById("chartBackground");
    const total = filtered.reduce((s, r) => s + r.n, 0);
    const dims = [
      { key: "emakeel", title: "Emakeel (top 5)" },
      { key: "elukoht", title: "Elukoht (top 5)" },
      { key: "sugu", title: "Sugu" },
      { key: "korpus", title: "Alamkorpus (top 5)" },
      { key: "haridus", title: "Haridustase" },
      { key: "abivahendid", title: "Abivahendite kasutus" },
    ];

    host.innerHTML = dims.map((d) => {
      const map = {};
      for (const r of filtered) {
        const v = isValid(r[d.key]) ? r[d.key] : "NA";
        map[v] = (map[v] || 0) + r.n;
      }
      const items = Object.entries(map).sort((a, b) => b[1] - a[1]).slice(0, 5);
      const rowsHtml = items.map(([k, cnt]) => {
        const pct = total > 0 ? (100 * cnt) / total : 0;
        return `<div class="mini-bar-row">
          <span title="${esc(k)}">${esc(k)}</span>
          <div class="mini-track"><div class="mini-fill" style="width:${pct.toFixed(1)}%"></div></div>
          <span style="text-align:right">${pct.toFixed(0)}% (${fmtInt(cnt)})</span>
        </div>`;
      }).join("");
      return `<div class="mini-box"><h4>${esc(d.title)}</h4>${rowsHtml}</div>`;
    }).join("");
  }

  // ========================================================================
  // Statistiliste testide sakk (Tab 2)
  // ========================================================================
  function renderStatsTab(filtered) {
    const container = document.getElementById("statsContainer");
    const disp = document.getElementById("selMatrixDisplay").value;

    const pairs = [
      {
        title: "1. Vanus × Keeletase (koondtasemed A, B, C)",
        rowKey: "vanus",
        colKey: "keeletase",
        rowOrder: AGE_VALID,
        colOrder: LEVEL_BROAD_VALID,
        rowTransform: normCat,
        colTransform: broadLevel,
        rowLabel: (k) => AGE_LABELS[k] || k,
        colLabel: (k) => k === "__NA__" ? "NA" : `Tase ${k}`,
        isOrdinal: true,
      },
      {
        title: "2. Tekstitüüp × Keeletase (koondtasemed A, B, C)",
        rowKey: "tekstityyp",
        colKey: "keeletase",
        rowOrder: ALL_GENRES_SORTED,
        colOrder: LEVEL_BROAD_VALID,
        rowTransform: normCat,
        colTransform: broadLevel,
        rowLabel: (k) => k === "__NA__" ? "NA" : k,
        colLabel: (k) => k === "__NA__" ? "NA" : `Tase ${k}`,
        isOrdinal: false,
        kwOrdinalCols: true,
      },
      {
        title: "3. Vanus × Tekstitüüp",
        rowKey: "vanus",
        colKey: "tekstityyp",
        rowOrder: AGE_VALID,
        colOrder: ALL_GENRES_SORTED,
        rowTransform: normCat,
        colTransform: normCat,
        rowLabel: (k) => AGE_LABELS[k] || k,
        colLabel: (k) => k === "__NA__" ? "NA" : k,
        isOrdinal: false,
      },
    ];

    container.innerHTML = pairs.map((cfg) => {
      // Kasuta ainult valikus esinevaid kehtivaid (või ka NA kui sees) kategooriaid
      const rowsSub = filtered.filter((r) => isValid(r[cfg.rowKey]) && isValid(r[cfg.colKey]));
      const activeR = cfg.rowOrder.filter((rv) => rowsSub.some((r) => cfg.rowTransform(r[cfg.rowKey]) === rv));
      const activeC = cfg.colOrder.filter((cv) => rowsSub.some((r) => cfg.colTransform(r[cfg.colKey]) === cv));

      if (activeR.length < 2 || activeC.length < 2) {
        return `<div class="stat-panel">
          <h3>${esc(cfg.title)}</h3>
          <p class="stat-note">Testi arvutamiseks on vaja vähemalt 2 kategooriat mõlemas tunnuses (hetkel aktiivseid rühmi: ${activeR.length} × ${activeC.length}, kehtivaid ridu: ${fmtInt(rowsSub.reduce((s, r) => s + r.n, 0))}). Laienda filtri valikut.</p>
        </div>`;
      }

      const mat = activeR.map((rv) => activeC.map((cv) =>
        rowsSub.filter((r) => cfg.rowTransform(r[cfg.rowKey]) === rv && cfg.colTransform(r[cfg.colKey]) === cv).reduce((s, r) => s + r.n, 0)
      ));
      const st = analyzeMatrix(mat);
      const ord = (cfg.isOrdinal || cfg.kwOrdinalCols) ? ordinalAndKruskal(mat) : null;

      let badges = `
        <span class="stat-badge"><strong>N =</strong> ${fmtInt(st.n)}</span>
        <span class="stat-badge"><strong>chi² =</strong> ${st.chi2.toFixed(2)} (df=${st.df})</span>
        <span class="stat-badge"><strong>G² =</strong> ${st.g2.toFixed(2)}</span>
        <span class="stat-badge"><strong>p =</strong> ${fmtP(st.pChi2)}</span>
        <span class="stat-badge"><strong>Craméri V_corr =</strong> ${st.cramerVCorr.toFixed(4)}</span>
        <span class="stat-badge"><strong>Theili U(veerg|rida) =</strong> ${(100 * st.uYGivenX).toFixed(1)}%</span>
      `;
      if (ord) {
        if (cfg.isOrdinal) {
          badges += `<span class="stat-badge"><strong>Spearmani ρ =</strong> ${ord.rho >= 0 ? "+" : ""}${ord.rho.toFixed(4)}</span>`;
          badges += `<span class="stat-badge"><strong>Kendalli τ_b =</strong> ${ord.tauB >= 0 ? "+" : ""}${ord.tauB.toFixed(4)}</span>`;
        }
        badges += `<span class="stat-badge"><strong>Kruskal–Wallise H =</strong> ${ord.kwH.toFixed(2)} (ε²=${ord.eps2.toFixed(3)}, p=${fmtP(ord.kwP)})</span>`;
      }

      const sigText = st.pChi2 < 0.001
        ? "Seos kahe tunnuse vahel on statistiliselt väga tugevalt oluline (p < 0.001)."
        : (st.pChi2 < 0.05 ? "Seos kahe tunnuse vahel on statistiliselt oluline (p < 0.05)." : "Statistiliselt olulist sõltuvust valitud alamhulgal ei tuvastatud (p ≥ 0.05).");

      let tbl = `<table class="matrix-table"><thead><tr><th></th>${activeC.map((c) => `<th>${esc(cfg.colLabel(c))}</th>`).join("")}<th class="num">Kokku</th></tr></thead><tbody>`;
      activeR.forEach((rv, i) => {
        const rs = st.rowSums[i];
        tbl += `<tr><th>${esc(cfg.rowLabel(rv))}</th>`;
        activeC.forEach((_, j) => {
          const obs = mat[i][j];
          const pct = rs > 0 ? (100 * obs) / rs : 0;
          const z = st.adjRes[i][j];
          const exp = st.expected[i][j];
          let cellTxt = "";
          let style = "";
          if (disp === "count_pct") cellTxt = `${fmtInt(obs)} (${pct.toFixed(1)}%)`;
          else if (disp === "z_res") {
            cellTxt = `z = ${z >= 0 ? "+" : ""}${z.toFixed(2)}`;
            if (Math.abs(z) >= 2) {
              const alpha = Math.min(0.35, Math.abs(z) * 0.04);
              style = z > 0 ? `background:rgba(220,38,38,${alpha.toFixed(2)})` : `background:rgba(37,99,235,${alpha.toFixed(2)})`;
            }
          } else {
            cellTxt = `${fmtInt(obs)} / ood. ${exp.toFixed(1)}`;
          }
          tbl += `<td class="num" style="${style}">${esc(cellTxt)}</td>`;
        });
        tbl += `<td class="num"><strong>${fmtInt(rs)}</strong></td></tr>`;
      });
      tbl += `</tbody></table>`;

      return `<div class="stat-panel">
        <h3>${esc(cfg.title)}</h3>
        <div class="stat-badges">${badges}</div>
        <p class="stat-note">${esc(sigText)}</p>
        <div class="matrix-wrap">${tbl}</div>
      </div>`;
    }).join("");
  }

  // ========================================================================
  // Koondtabel ja CSV eksport (Tab 3)
  // ========================================================================
  let lastFiltered = [];
  function renderTableOnly() {
    const tbody = document.getElementById("dataTableBody");
    const summary = document.getElementById("tableSummary");
    const q = state.tableSearch;
    let rows = lastFiltered;
    if (q) {
      rows = rows.filter((r) =>
        [r.vanus, r.tekstityyp, r.keeletase, r.korpus, r.emakeel, r.elukoht, r.sugu, r.haridus]
          .some((v) => String(v).toLowerCase().includes(q))
      );
    }

    const { col, dir } = state.tableSort;
    rows = [...rows].sort((a, b) => {
      if (col === "n") return (a.n - b.n) * dir;
      return String(a[col]).localeCompare(String(b[col]), "et") * dir;
    });

    const totDocs = rows.reduce((s, r) => s + r.n, 0);
    const shown = rows.slice(0, 200);
    summary.textContent = `Kuvatakse ${shown.length} koondrida ${rows.length}-st (kokku ${fmtInt(totDocs)} dokumenti)`;

    const fmtVal = (v) => (isValid(v) ? esc(v) : '<span style="color:#94a3b8">NA</span>');
    tbody.innerHTML = shown.map((r) => `<tr>
      <td>${fmtVal(r.vanus)}</td>
      <td>${fmtVal(r.tekstityyp)}</td>
      <td>${fmtVal(r.keeletase)}</td>
      <td>${fmtVal(r.korpus)}</td>
      <td>${fmtVal(r.emakeel)}</td>
      <td>${fmtVal(r.elukoht)}</td>
      <td>${fmtVal(r.sugu)}</td>
      <td>${fmtVal(r.haridus)}</td>
      <td>${fmtVal(r.abivahendid)}</td>
      <td class="num"><strong>${fmtInt(r.n)}</strong></td>
    </tr>`).join("");
  }

  function exportCsv() {
    const headers = ["vanus", "tekstityyp", "keeletase", "korpus", "emakeel", "elukoht", "sugu", "haridus", "abivahendid", "n"];
    const lines = [headers.join(",")];
    lastFiltered.forEach((r) => {
      lines.push(headers.map((h) => `"${String(r[h] || "NA").replace(/"/g, '""')}"`).join(","));
    });
    const blob = new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "korpus_valitud_koond.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // ========================================================================
  // Peamine renderdamine
  // ========================================================================
  function renderCurrent() {
    const filtered = getFilteredRecords();
    lastFiltered = filtered;
    const totalN = filtered.reduce((s, r) => s + r.n, 0);

    // KPI-d
    document.getElementById("kpiCount").textContent = fmtInt(totalN);
    document.getElementById("kpiShare").textContent = `${((100 * totalN) / RAW.totalRows).toFixed(1)}% kogu andmestikust (${fmtInt(RAW.totalRows)})`;

    const banner = document.getElementById("contextBanner");
    const emptyEl = document.getElementById("emptyState");

    if (totalN === 0) {
      banner.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      document.querySelector(".tabs").classList.add("hidden");
      document.querySelectorAll(".tab-panel").forEach((p) => p.style.display = "none");
      document.getElementById("kpiTopLevel").textContent = "–";
      document.getElementById("kpiLevelMix").textContent = "–";
      document.getElementById("kpiTopAgeGenre").textContent = "–";
      document.getElementById("kpiVtkComplete").textContent = "–";
      document.getElementById("kpiEstL1").textContent = "–";
      document.getElementById("kpiTopKorpus").textContent = "–";
      return;
    }
    emptyEl.classList.add("hidden");
    document.querySelector(".tabs").classList.remove("hidden");
    document.querySelectorAll(".tab-panel").forEach((p) => p.style.display = "");

    const cydrN = filtered.filter((r) => r.korpus === "cYDRkpymb").reduce((s, r) => s + r.n, 0);
    if (cydrN > 0 && !state.excludeCydr) {
      banner.classList.remove("hidden");
      banner.innerHTML = `<span>Valikus sisaldub <strong>${fmtInt(cydrN)}</strong> teksti alamkorpusest <code>cYDRkpymb</code> (peamiselt eesti emakeelega autorite C2-arvamuslood), mis võib vanuse–keeletaseme seost ülespoole nihutada (Simpsoni paradoks).</span>
        <button type="button" class="banner-btn" id="btnQuickExcludeCydr">Välista cYDRkpymb</button>`;
      document.getElementById("btnQuickExcludeCydr").addEventListener("click", () => {
        state.excludeCydr = true;
        clearActivePreset();
        syncAndRender();
      });
    } else {
      banner.classList.add("hidden");
    }

    // Domineeriv keeletase
    const lvlCnt = { A: 0, B: 0, C: 0, __NA__: 0 };
    const ageCnt = {}, genCnt = {}, korpCnt = {};
    let vtkComplete = 0, estL1 = 0;

    for (const r of filtered) {
      lvlCnt[broadLevel(r.keeletase)] += r.n;
      const ag = normCat(r.vanus);
      const tg = normCat(r.tekstityyp);
      ageCnt[ag] = (ageCnt[ag] || 0) + r.n;
      genCnt[tg] = (genCnt[tg] || 0) + r.n;
      korpCnt[r.korpus] = (korpCnt[r.korpus] || 0) + r.n;
      if (isValid(r.vanus) && isValid(r.tekstityyp) && isValid(r.keeletase)) vtkComplete += r.n;
      if (r.emakeel === "eesti") estL1 += r.n;
    }

    const validLvlTotal = lvlCnt.A + lvlCnt.B + lvlCnt.C;
    if (validLvlTotal > 0) {
      const topL = ["A", "B", "C"].sort((x, y) => lvlCnt[y] - lvlCnt[x])[0];
      document.getElementById("kpiTopLevel").textContent = `${topL}-tase (${((100 * lvlCnt[topL]) / validLvlTotal).toFixed(1)}%)`;
      document.getElementById("kpiLevelMix").textContent = `A: ${((100 * lvlCnt.A) / validLvlTotal).toFixed(0)}% · B: ${((100 * lvlCnt.B) / validLvlTotal).toFixed(0)}% · C: ${((100 * lvlCnt.C) / validLvlTotal).toFixed(0)}%`;
    } else {
      document.getElementById("kpiTopLevel").textContent = "Puudub (NA)";
      document.getElementById("kpiLevelMix").textContent = "Kehtivad tasemed puuduvad";
    }

    const topAge = Object.entries(ageCnt).sort((a, b) => b[1] - a[1])[0];
    const topGen = Object.entries(genCnt).sort((a, b) => b[1] - a[1])[0];
    document.getElementById("kpiTopAgeGenre").textContent = `${AGE_TINY[topAge[0]] || topAge[0]} · ${topGen[0] === "__NA__" ? "NA" : topGen[0]}`;
    document.getElementById("kpiVtkComplete").textContent = `Täielikke V+T+K kolmikuid: ${fmtInt(vtkComplete)} (${((100 * vtkComplete) / totalN).toFixed(1)}%)`;

    const topKorp = Object.entries(korpCnt).sort((a, b) => b[1] - a[1])[0];
    document.getElementById("kpiEstL1").textContent = `${((100 * estL1) / totalN).toFixed(1)}% emakeel='eesti'`;
    document.getElementById("kpiTopKorpus").textContent = `Peamine korpus: ${topKorp[0]} (${((100 * topKorp[1]) / totalN).toFixed(0)}%)`;

    renderChartAgeLevel(filtered);
    renderChartTrend(filtered);
    renderChartGenreLevel(filtered);
    renderChartAgeGenre(filtered);
    renderBackgroundProfile(filtered);
    renderStatsTab(filtered);
    renderTableOnly();
  }

  function syncAndRender() {
    syncFilterUI();
    renderCurrent();
  }

  function initDeepGallery() {
    const host = document.getElementById("deepGallery");
    host.innerHTML = DEEP_CHARTS.map((c) => `<div class="deep-card">
      <h4>${esc(c.title)}</h4>
      <p>${esc(c.desc)}</p>
      <img src="${esc(c.file)}" alt="${esc(c.title)}" loading="lazy" />
    </div>`).join("");
  }

  function initTooltips() {
    const tip = document.getElementById("tooltip");
    document.addEventListener("mousemove", (e) => {
      const target = e.target.closest(".tip-target");
      if (!target) {
        tip.classList.add("hidden");
        return;
      }
      tip.textContent = target.dataset.tip || "";
      tip.classList.remove("hidden");
      const x = Math.min(window.innerWidth - 290, e.clientX + 14);
      const y = Math.min(window.innerHeight - 80, e.clientY + 14);
      tip.style.left = x + "px";
      tip.style.top = y + "px";
    });
  }

  buildFilterUI();
  initDeepGallery();
  initTooltips();
  syncAndRender();
})();
