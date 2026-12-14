"""Pesquisa de volatilidade pré-registrada em docs/PREREGISTRO_VOLATILIDADE_2026-12-14.md.

Uso: python3 -I scripts/run_volatilidade.py <csv_prices_longo> <out_dir>
Gera previsões (pickle), tabelas de métricas (CSV) e um JSON com o veredito.
"""
from __future__ import annotations

import json
import os
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from src.volatility import models as M  # noqa: E402
from src.volatility.metrics import diebold_mariano, log_mse, mincer_zarnowitz, qlike  # noqa: E402
from src.volatility.overlay import (  # noqa: E402
    TARGET_VOL, annualize_daily_var, backtest, inverse_vol_weights, perf, vol_target_exposure,
)
from src.volatility.targets import adtv, eligible_mask, forward_rv, liquidity_band, log_returns  # noqa: E402

warnings.filterwarnings("ignore")

CSV, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)

HORIZONS = (5, 10)
CANDIDATES = ("M1", "M2", "M3", "M4")
BASELINE = "M0"
DEV = (pd.Timestamp("2013-01-01"), pd.Timestamp("2022-12-31"))
HOLD = (pd.Timestamp("2023-01-01"), pd.Timestamp("2026-11-30"))
STRESS = (pd.Timestamp("2026-10-19"), pd.Timestamp("2026-10-23"))
SUBS = {"2023-2024": ("2023-01-01", "2024-12-31"), "2025": ("2025-01-01", "2025-12-31"),
        "2026_jan_nov": ("2026-01-01", "2026-11-30")}
COST_BASE, COST_2X = 0.0015, 0.0030
CDI_ANNUAL = 0.145
CDI_DAILY = (1 + CDI_ANNUAL) ** (1 / 252) - 1
FEATS = ["lnd", "lnw", "lnm", "ln63", "ret21", "ret63", "absr", "volratio", "liq",
         "idx_lnw", "idx_ret21", "regime"]
HAR_FEATS = ["lnd", "lnw", "lnm"]
LGBM_PARAMS = dict(num_leaves=31, learning_rate=0.05, n_estimators=300, min_child_samples=100,
                   random_state=42, verbose=-1)
EPS = 2.5e-7  # piso de variância diária (0,05%): evita ln(0) em pregões sem variação

# ---------------------------------------------------------------- dados
d = pd.read_csv(CSV, parse_dates=["date"])
px = d.pivot_table(index="date", columns="ticker", values="adjclose").sort_index()
vol = d.pivot_table(index="date", columns="ticker", values="volume").sort_index()
IDX = "^BVSP"
panel = [c for c in px.columns if c != IDX]
P, V = px[panel], vol[panel]
R = log_returns(P)
S = P.pct_change(fill_method=None)
cal = P.index
pos = {t: i for i, t in enumerate(cal)}
LIQ = adtv(P, V)
ELIG = eligible_mask(P, LIQ)
BAND = liquidity_band(LIQ, ELIG)
RVH = {h: forward_rv(R, h).clip(lower=EPS) for h in HORIZONS}

# ---------------------------------------------------------- M0, M1, M3
F = {"M0": {h: M.naive_forecast(R, 21) for h in HORIZONS},
     "M1": {h: M.ewma_forecast(R) for h in HORIZONS}}


def garch_forecasts():
    from arch import arch_model
    out = {h: pd.DataFrame(np.nan, index=cal, columns=panel) for h in HORIZONS}
    years = range(2010, 2027)
    starts = [cal[cal >= pd.Timestamp(f"{y}-01-01")][0] for y in years if (cal >= pd.Timestamp(f"{y}-01-01")).any()]
    for col in panel:
        r_all = R[col].to_numpy() * 100
        for k, t0 in enumerate(starts):
            t1 = starts[k + 1] if k + 1 < len(starts) else cal[-1] + pd.Timedelta(days=1)
            p0 = pos[t0]
            p1 = pos[cal[cal < t1][-1]] + 1
            hist = r_all[max(0, p0 - 1500):p0]
            hist = hist[~np.isnan(hist)]
            if len(hist) < 300 or np.isnan(r_all[p0:p1]).all():
                continue
            try:
                res = arch_model(hist, mean="Zero", vol="GARCH", p=1, o=1, q=1, dist="normal").fit(disp="off")
                om, a, g, b = (res.params["omega"], res.params["alpha[1]"], res.params["gamma[1]"],
                                res.params["beta[1]"])
            except Exception:
                continue
            seg = r_all[max(0, p0 - 250):p1]
            s2 = M.garch_path(seg, om, a, g, b)[-(p1 - p0):]
            for h in HORIZONS:
                mh = M.garch_mean_horizon(s2, om, a, g, b, h) / 1e4
                out[h].iloc[p0:p1, out[h].columns.get_loc(col)] = mh
    return out


F["M3"] = garch_forecasts()

# ---------------------------------------------------- painel M2 e M4
def ln(x):
    return np.log(x + EPS)


feat = {}
R2 = R ** 2
feat["lnd"] = ln(R2)
feat["lnw"] = ln(R2.rolling(5, min_periods=5).mean())
feat["lnm"] = ln(R2.rolling(22, min_periods=22).mean())
feat["ln63"] = ln(R2.rolling(63, min_periods=50).mean())
feat["ret21"] = np.log(P).diff(21)
feat["ret63"] = np.log(P).diff(63)
feat["absr"] = R.abs()
feat["volratio"] = np.log(V.rolling(21, min_periods=15).mean() / V.rolling(252, min_periods=200).mean())
feat["liq"] = np.log(LIQ.where(LIQ > 0))
ib = px[IDX]
ib_r = np.log(ib).diff()
feat["idx_lnw"] = pd.DataFrame({c: ln((ib_r ** 2).rolling(5, min_periods=5).mean()) for c in panel})
feat["idx_ret21"] = pd.DataFrame({c: np.log(ib).diff(21) for c in panel})
feat["regime"] = pd.DataFrame({c: (ib > ib.rolling(200, min_periods=200).mean()).astype(float) for c in panel})
X = pd.concat({k: v.stack() for k, v in feat.items()}, axis=1)
X.index.names = ["date", "ticker"]
X["elig"] = ELIG.stack().reindex(X.index).fillna(False).astype(bool)
X["date_pos"] = X.index.get_level_values("date").map(pos).to_numpy()


TICK_POS = {c: j for j, c in enumerate(panel)}
X["tk_pos"] = X.index.get_level_values("ticker").map(TICK_POS).to_numpy()


def panel_forecasts():
    out = {"M2": {}, "M4": {}}
    arr = {(m, h): np.full((len(cal), len(panel)), np.nan) for m in ("M2", "M4") for h in HORIZONS}
    for h in HORIZONS:
        y = np.log(RVH[h]).stack().reindex(X.index)
        X[f"y{h}"] = y.to_numpy()
    for y_year in range(2010, 2027):
        starts = cal[cal >= pd.Timestamp(f"{y_year}-01-01")]
        if len(starts) == 0:
            break
        T = starts[0]
        Tpos = pos[T]
        nxt = cal[cal >= pd.Timestamp(f"{y_year + 1}-01-01")]
        Tnext = pos[nxt[0]] if len(nxt) else len(cal)
        for h in HORIZONS:
            cut = Tpos - 10 - h  # rótulo de (t,h) termina em t+h ≤ T − embargo
            yy = X[f"y{h}"]
            train = X[(X["date_pos"] <= cut) & X["elig"] & yy.notna() & X[FEATS].notna().all(axis=1)]
            test_mask = (X["date_pos"] >= Tpos) & (X["date_pos"] < Tnext) & X[FEATS].notna().all(axis=1)
            test = X[test_mask]
            if len(train) < 1000 or test.empty:
                continue
            Xt = np.column_stack([np.ones(len(train)), train[HAR_FEATS].to_numpy()])
            beta, *_ = np.linalg.lstsq(Xt, train[f"y{h}"].to_numpy(), rcond=None)
            res = train[f"y{h}"].to_numpy() - Xt @ beta
            smear = float(np.mean(np.exp(res)))
            pred = np.column_stack([np.ones(len(test)), test[HAR_FEATS].to_numpy()]) @ beta
            fv = np.exp(pred) * smear
            _put(arr[("M2", h)], test, fv)
            import lightgbm as lgb
            mdl = lgb.LGBMRegressor(**LGBM_PARAMS).fit(train[FEATS], train[f"y{h}"])
            res4 = train[f"y{h}"].to_numpy() - mdl.predict(train[FEATS])
            sm4 = float(np.mean(np.exp(res4)))
            fv4 = np.exp(mdl.predict(test[FEATS])) * sm4
            _put(arr[("M4", h)], test, fv4)
        print(f"painel ano {y_year} ok", flush=True)
    for (m, h), a in arr.items():
        out[m][h] = pd.DataFrame(a, index=cal, columns=panel)
    return out


def _put(a, test, values):
    a[test["date_pos"].to_numpy(), test["tk_pos"].to_numpy().astype(int)] = values


pf = panel_forecasts()
F["M2"], F["M4"] = pf["M2"], pf["M4"]
pd.to_pickle({"F": F, "RVH": RVH, "ELIG": ELIG, "BAND": BAND, "LIQ": LIQ}, os.path.join(OUT, "previsoes.pkl"))
print("previsões salvas", flush=True)


# ================================================================ avaliação
def stacked(wide, mask_wide=None):
    s = wide.stack()
    return s


def row_losses(h, m):
    Fm = F[m][h]
    RV = RVH[h]
    ok = ELIG & RV.notna() & Fm.notna() & (Fm > 0) & (RV > 0) & np.isfinite(Fm) & np.isfinite(RV)
    ok = ok & (pd.DataFrame(cal, index=cal, columns=["d"]).index.to_series().to_frame().reindex(ELIG.index).values.reshape(-1, 1) >= pd.Timestamp("2013-01-01"))
    ok = ok & (pd.DataFrame(cal, index=cal, columns=["d"]).index.to_series().to_frame().reindex(ELIG.index).values.reshape(-1, 1) <= HOLD[1])
    rv = RV.where(ok).stack()
    f = Fm.where(ok).stack()
    q = pd.Series(qlike(rv.values, f.values), index=rv.index)
    lm = pd.Series(log_mse(rv.values, f.values), index=rv.index)
    band = BAND.where(ok).stack().reindex(rv.index)
    out = pd.DataFrame({"rv": rv, "f": f, "q": q, "lm": lm, "band": band})
    return out.dropna(subset=["rv", "f", "q"])


EVAL = {}
res_rows = []
for h in HORIZONS:
    for m in ["M0", "M1", "M2", "M3", "M4"]:
        EVAL[(m, h)] = row_losses(h, m)
    base = EVAL[("M0", h)]
    base_date = base.groupby(level=0)["q"].mean()
    for m in ["M0", "M1", "M2", "M3", "M4"]:
        e = EVAL[(m, h)]
        dates = e.index.get_level_values(0)
        dev = e[(dates >= DEV[0]) & (dates <= DEV[1])]
        hold = e[(dates >= HOLD[0]) & (dates <= HOLD[1])]
        ex_stress = hold[~((hold.index.get_level_values(0) >= STRESS[0]) & (hold.index.get_level_values(0) <= STRESS[1]))]
        mz_a, mz_b, mz_r2 = mincer_zarnowitz(hold["rv"].values, hold["f"].values) if len(hold) else (np.nan,) * 3
        row = {"modelo": m, "h": h, "qlike_dev": dev["q"].mean(), "qlike_hold": hold["q"].mean(),
               "logmse_hold": hold["lm"].mean(), "mz_R2_hold": mz_r2, "mz_beta_hold": mz_b,
               "qlike_hold_sem_estresse": ex_stress["q"].mean()}
        # DM contra M0 no holdout (média diária cross-seccional)
        hd = hold.groupby(level=0)["q"].mean()
        bd = base[(base.index.get_level_values(0) >= HOLD[0]) & (base.index.get_level_values(0) <= HOLD[1])].groupby(level=0)["q"].mean()
        common = hd.index.intersection(bd.index)
        stat, p = diebold_mariano(hd.loc[common].values, bd.loc[common].values, lag=h)
        row.update({"DM_stat_vs_M0": stat, "DM_p_vs_M0": p})
        for name, (a, b) in SUBS.items():
            sub = hold[(hold.index.get_level_values(0) >= pd.Timestamp(a)) & (hold.index.get_level_values(0) <= pd.Timestamp(b))]
            row[f"dq_vs_M0_{name}"] = sub["q"].mean() - base[(base.index.get_level_values(0) >= pd.Timestamp(a)) & (base.index.get_level_values(0) <= pd.Timestamp(b))]["q"].mean()
        row["dq_vs_M0_hold"] = hold["q"].mean() - bd.mean() if len(bd) else np.nan
        for bnd in ["Alta", "Media", "Baixa"]:
            sb = hold[hold["band"] == bnd]
            bb = base[(base.index.get_level_values(0) >= HOLD[0]) & (base.index.get_level_values(0) <= HOLD[1]) & (base["band"] == bnd)]
            row[f"dq_vs_M0_faixa_{bnd}"] = sb["q"].mean() - bb["q"].mean() if len(sb) and len(bb) else np.nan
        row["n_hold_obs"] = len(hold)
        row["ativos_elegiveis_medio_dia_hold"] = float(ELIG.loc[HOLD[0]:HOLD[1]].sum(axis=1).mean())
        res_rows.append(row)

tab = pd.DataFrame(res_rows)
tab.to_csv(os.path.join(OUT, "metricas_volatilidade.csv"), index=False)
print(tab.round(5).to_string(), flush=True)

# M* escolhido no desenvolvimento (entre M1..M4), por horizonte
choice = {}
for h in HORIZONS:
    t = tab[(tab.h == h) & (tab.modelo.isin(CANDIDATES))]
    choice[h] = t.sort_values("qlike_dev").iloc[0]["modelo"]
print("M* por horizonte:", choice, flush=True)

verdict = {}
for h in HORIZONS:
    r = tab[(tab.h == h) & (tab.modelo == choice[h])].iloc[0]
    crit1 = bool(r["DM_p_vs_M0"] < 0.05 / 4 and r["dq_vs_M0_hold"] < 0)
    crit2 = bool(all(r[f"dq_vs_M0_{k}"] < 0 for k in SUBS))
    crit3 = bool(r["qlike_hold_sem_estresse"] < tab[(tab.h == h) & (tab.modelo == BASELINE)].iloc[0]["qlike_hold_sem_estresse"])
    bands = [r[f"dq_vs_M0_faixa_{b}"] < 0 for b in ["Alta", "Media", "Baixa"] if not np.isnan(r[f"dq_vs_M0_faixa_{b}"])]
    crit4 = bool(sum(bands) >= 2)
    verdict[f"h{h}"] = {"M_estrela": choice[h], "criterio1_DM_holdout": crit1,
                        "criterio2_subperiodos": crit2, "criterio3_sem_estresse": crit3,
                        "criterio4_faixas_liquidez": crit4, "passa": crit1 and crit2 and crit3 and crit4}
print(json.dumps(verdict, indent=2, ensure_ascii=False), flush=True)
json.dump(verdict, open(os.path.join(OUT, "veredito_volatilidade.json"), "w"), indent=2, ensure_ascii=False)


# ================================================================ overlays de carteira
# Decisões no último pregão de cada semana. Seleção de B2 no último decisor de cada mês.
# Custo por lado e sensibilidade 2x. Caixa remunerado a CDI (aproximação fixa).
Mstar = choice[5]
FS = F[Mstar][5]  # previsão diária de variância para decisão semanal (h=5), mesmo M* do h=5
iso = pd.Series(cal, index=cal).dt.isocalendar()
wk_key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
weekly = pd.Series(cal, index=cal).groupby(wk_key.values).last()
weekly = pd.DatetimeIndex(weekly.values)
weekly = weekly[(weekly >= HOLD[0]) & (weekly <= HOLD[1])]
mon_key = pd.Series(cal, index=cal).dt.to_period("M")
month_last = set(pd.Series(cal, index=cal).groupby(mon_key.values).last().values)
MOMENTUM = P.shift(21) / P.shift(252) - 1
STOCKS = [c for c in panel if c not in ("BOVA11.SA", "SMAL11.SA")]
SIG_ANN = pd.DataFrame(annualize_daily_var(FS.to_numpy()), index=FS.index, columns=FS.columns)

sched = {"B1": {}, "B1VT": {}, "B2": {}, "B2VT": {}, "B2IV": {}}
held_names, held_iv = None, None
for d in weekly:
    sigma_b = SIG_ANN.loc[d, "BOVA11.SA"]
    e_b = float(vol_target_exposure(np.array([sigma_b]))[0])
    sched["B1"][d] = pd.Series({"BOVA11.SA": 1.0})
    sched["B1VT"][d] = pd.Series({"BOVA11.SA": e_b})
    if d in month_last or held_names is None:
        ok = ELIG.loc[d, STOCKS] & BAND.loc[d, STOCKS].isin(["Alta", "Media"]) & MOMENTUM.loc[d, STOCKS].notna()
        cand = MOMENTUM.loc[d, STOCKS][ok].sort_values(ascending=False)
        held_names = list(cand.index[:8])
        w_iv = inverse_vol_weights(SIG_ANN.loc[d, held_names] / 252)
        held_iv = w_iv
    base = pd.Series(1 / 8, index=held_names)
    sched["B2"][d] = base
    sig_port = float((base * SIG_ANN.loc[d, held_names]).sum())
    e2 = float(vol_target_exposure(np.array([sig_port]))[0])
    sched["B2VT"][d] = base * e2
    sig_iv = float((held_iv * SIG_ANN.loc[d, held_iv.index]).sum())
    e_iv = float(vol_target_exposure(np.array([sig_iv]))[0])
    sched["B2IV"][d] = held_iv * e_iv

ret_s = S[panel].loc[HOLD[0]:HOLD[1]].fillna(0.0)
cdi_s = pd.Series(CDI_DAILY, index=cal).loc[HOLD[0]:HOLD[1]]
results = {}
for name, s in sched.items():
    for cost_label, cost in [("base", COST_BASE), ("2x", COST_2X)]:
        daily = backtest(s, ret_s, cdi_s, cost)
        p_all = perf(daily, cdi_s)
        mask = ~((daily.index >= STRESS[0]) & (daily.index <= STRESS[1]))
        p_ex = perf(daily[mask], cdi_s)
        st = daily[~mask]
        results[(name, cost_label)] = {**p_all, **{"sharpe_sem_estresse": p_ex.get("sharpe_excesso"),
                                                    "mdd_sem_estresse": p_ex.get("mdd"),
                                                    "retorno_janela_estresse": float((1 + st).prod() - 1)}}
ov = pd.DataFrame(results).T
ov.to_csv(os.path.join(OUT, "overlays_holdout.csv"))
print(ov.round(4).to_string(), flush=True)

criteria = {}
for ov_name, base_name in [("B1VT", "B1"), ("B2VT", "B2"), ("B2IV", "B2")]:
    o = results[(ov_name, "base")]
    b = results[(base_name, "base")]
    crit = {
        "delta_sharpe": o["sharpe_excesso"] - b["sharpe_excesso"],
        "delta_mdd_melhor": o["mdd"] - b["mdd"],
        "delta_sharpe_sem_estresse": o["sharpe_sem_estresse"] - b["sharpe_sem_estresse"],
        "sharpe_vs_BOVA11": o["sharpe_excesso"] - results[("B1", "base")]["sharpe_excesso"],
        "custo_2x_delta_sharpe": results[(ov_name, "2x")]["sharpe_excesso"] - results[(base_name, "2x")]["sharpe_excesso"],
    }
    crit["passa"] = bool(crit["delta_sharpe"] > 0 and crit["delta_mdd_melhor"] > 0
                         and crit["delta_sharpe_sem_estresse"] > 0)
    criteria[ov_name] = crit
print(json.dumps(criteria, indent=2, ensure_ascii=False), flush=True)
json.dump({"overlays": criteria, "M_estrela_h5": Mstar},
          open(os.path.join(OUT, "veredito_overlays.json"), "w"), indent=2, ensure_ascii=False)
print("FIM", flush=True)
