"""Pesquisa com histórico longo: C1 baixa vol, C2 mom 12-1, C3 combinação.
Pré-registro: docs/PREREGISTRO_PESQUISA_LONGA_2026-12-13.md
Uso: python3 -I scripts/run_pesquisa_longa.py <csv_prices> <out_dir>
"""
import sys, os, json, math
import numpy as np
import pandas as pd

CSV, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)

# CDI anual médio aproximado (memória, NÃO da série BCB). Limitação documentada.
CDI_ANUAL = {2008:0.1264,2009:0.0990,2010:0.0975,2011:0.1166,2012:0.0850,2013:0.0817,
             2014:0.1077,2015:0.1334,2016:0.1398,2017:0.0992,2018:0.0643,2019:0.0597,
             2020:0.0275,2021:0.0442,2022:0.1205,2023:0.1313,2024:0.1088,2025:0.1450,2026:0.1450}

N_HOLD = 8
COST_BASE, COST_2X = 0.0015, 0.0030
MIN_ADTV = 2_000_000
STRESS = (pd.Timestamp('2026-10-20'), pd.Timestamp('2026-10-30'))
HOLDOUT_START = pd.Timestamp('2023-07-01')

d = pd.read_csv(CSV, parse_dates=['date'])
px = d.pivot_table(index='date', columns='ticker', values='adjclose').sort_index()
vol = d.pivot_table(index='date', columns='ticker', values='volume').sort_index()
ibov = px['^BVSP']; bova = px['BOVA11.SA']
stocks = [c for c in px.columns if c not in ('^BVSP', 'BOVA11.SA')]
px_s = px[stocks]
ret = px_s.pct_change(fill_method=None)
adtv = (px_s * vol[stocks]).rolling(63, min_periods=40).median()
mom = px_s.shift(21) / px_s.shift(252) - 1
lowvol = ret.rolling(63, min_periods=50).std()
ibov_ma200 = ibov.rolling(200).mean()

# datas de rebalanceamento: último pregão de cada mês, com sinal calculado no fechamento
dates = px.index
month_end = pd.Series(dates, index=dates).groupby([dates.year, dates.month]).last().values
month_end = pd.DatetimeIndex(month_end)
month_end = month_end[(month_end >= pd.Timestamp('2010-01-01')) & (month_end <= dates[-1])]

def pick(name, t):
    eligible = px_s.loc[t].notna() & mom.loc[t].notna() & lowvol.loc[t].notna() & (adtv.loc[t] >= MIN_ADTV)
    e = eligible[eligible].index
    if len(e) < N_HOLD:
        return []
    if name == 'C1':
        s = lowvol.loc[t, e].sort_values()
    elif name == 'C2':
        s = mom.loc[t, e].sort_values(ascending=False)
    elif name == 'C3':
        rk = mom.loc[t, e].rank(ascending=False) + lowvol.loc[t, e].rank(ascending=True)
        s = rk.sort_values()
    return list(s.index[:N_HOLD])

def run(name, cost):
    rows = []
    prev_w = {}
    for i in range(len(month_end) - 1):
        t0, t1 = month_end[i], month_end[i + 1]
        risk_on = ibov.loc[t0] > ibov_ma200.loc[t0] if not np.isnan(ibov_ma200.loc[t0]) else False
        if name == 'BOVA11':
            w = {'BOVA11.SA': 1.0}; risk_on = True
        elif name == 'CDI':
            w = {}
        else:
            w = {k: 1 / N_HOLD for k in pick(name, t0)} if risk_on else {}
        # custo: turnover sobre pesos (inclui compra/venda)
        keys = set(w) | set(prev_w)
        turn = sum(abs(w.get(k, 0) - prev_w.get(k, 0)) for k in keys)
        c = turn * cost
        # retorno do período (buy-and-hold dentro do mês, pesos iniciais iguais)
        p0 = px.loc[t0]; p1 = px.loc[t1]
        r_assets = sum(wt * (p1[k] / p0[k] - 1) for k, wt in w.items()) if w else 0.0
        r_cash = (1 + CDI_ANUAL.get(t0.year, 0.12)) ** ((t1 - t0).days / 365.25) - 1
        r_cash_part = (1 - sum(w.values())) * r_cash
        r = r_assets + r_cash_part - c
        rows.append((t1, r, turn, risk_on, len(w)))
        prev_w = w
    s = pd.DataFrame(rows, columns=['date', 'ret', 'turn', 'risk_on', 'n']).set_index('date')
    return s

def metrics(r, label, cdi_r):
    if len(r) == 0:
        return {}
    eq = (1 + r).cumprod()
    years = (r.index[-1] - r.index[0]).days / 365.25
    total = eq.iloc[-1] - 1
    cagr = eq.iloc[-1] ** (1 / years) - 1 if years > 0 else np.nan
    ex = r - cdi_r.reindex(r.index)
    sharpe = (ex.mean() / ex.std(ddof=1)) * math.sqrt(12) if ex.std(ddof=1) > 0 else np.nan
    dd = (eq / eq.cummax() - 1).min()
    return {'label': label, 'total': total, 'cagr': cagr, 'sharpe_exc_cdi': sharpe, 'maxdd': dd,
            'n_periods': len(r), 'vol_ann': r.std(ddof=1) * math.sqrt(12)}

def window(r, a, b):
    return r[(r.index >= a) & (r.index <= b)]

def excl_stress(r):
    return r[~((r.index >= STRESS[0]) & (r.index <= STRESS[1]))]

results = {}
series = {}
for name in ['C1', 'C2', 'C3', 'BOVA11', 'CDI']:
    series[name] = run(name, COST_BASE)['ret']
    series[name + '_2x'] = run(name, COST_2X)['ret'] if name.startswith('C') else None

periods = {
    'amostra_completa': (pd.Timestamp('2010-01-01'), dates[-1]),
    '2010_2014': (pd.Timestamp('2010-01-01'), pd.Timestamp('2014-12-31')),
    '2015_2019': (pd.Timestamp('2015-01-01'), pd.Timestamp('2019-12-31')),
    '2020_2022': (pd.Timestamp('2020-01-01'), pd.Timestamp('2022-12-31')),
    '2023_2026_holdout': (HOLDOUT_START, dates[-1]),
}
table = []
for pname, (a, b) in periods.items():
    for name in ['C1', 'C2', 'C3', 'BOVA11', 'CDI']:
        r = window(series[name], a, b)
        m = metrics(r, name, window(series['CDI'], a, b)); m['periodo'] = pname; m['custo'] = 'base'
        table.append(m)
        if name.startswith('C'):
            m2 = metrics(window(series[name + '_2x'], a, b), name, window(series['CDI'], a, b)); m2['periodo'] = pname; m2['custo'] = '2x'
            table.append(m2)
    # sem janela de estresse
    for name in ['C1', 'C2', 'C3', 'BOVA11', 'CDI']:
        r = excl_stress(window(series[name], a, b))
        m = metrics(r, name, excl_stress(window(series['CDI'], a, b))); m['periodo'] = pname + '_sem_26_10'; m['custo'] = 'base'
        table.append(m)

tab = pd.DataFrame(table)
tab.to_csv(os.path.join(OUT, 'resumo_pesquisa_longa.csv'), index=False)
for name in ['C1', 'C2', 'C3', 'BOVA11', 'CDI']:
    series[name].to_csv(os.path.join(OUT, f'retornos_{name}.csv'), header=['ret'])
# --- veredito pré-registrado ---
def get(periodo, custo, label, col):
    x = tab[(tab.periodo == periodo) & (tab.custo == custo) & (tab.label == label)]
    return float(x[col].iloc[0])
verdict = []
for c in ['C1', 'C2', 'C3']:
    h, hb, hc = '2023_2026_holdout', 'holdout', None
    checks = {}
    checks['1_holdout_acima_BOVA11_e_CDI'] = get(h,'base',c,'total') > get(h,'base','BOVA11','total') and get(h,'base',c,'total') > get(h,'base','CDI','total')
    checks['1b_amostra_completa_acima_BOVA11_e_CDI'] = get('amostra_completa','base',c,'total') > get('amostra_completa','base','BOVA11','total') and get('amostra_completa','base',c,'total') > get('amostra_completa','base','CDI','total')
    checks['2_custo2x_acima_BOVA11_e_CDI_holdout'] = get(h,'2x',c,'total') > get(h,'base','BOVA11','total') and get(h,'2x',c,'total') > get(h,'base','CDI','total')
    checks['3_sharpe_melhor_e_DD_ate_1.2x'] = get(h,'base',c,'sharpe_exc_cdi') > get(h,'base','BOVA11','sharpe_exc_cdi') and abs(get(h,'base',c,'maxdd')) <= 1.2*abs(get(h,'base','BOVA11','maxdd'))
    subs = ['2010_2014','2015_2019','2020_2022','2023_2026_holdout']
    wins = sum(get(p,'base',c,'total') > get(p,'base','BOVA11','total') for p in subs)
    checks['4_acima_BOVA11_em_3_de_4_subperiodos'] = wins >= 3
    checks['5_rebalanceamentos_holdout_>=40'] = get(h,'base',c,'n_periods') >= 40
    verdict.append({'candidata': c, **{k: bool(v) for k,v in checks.items()}, 'subperiodos_acima_BOVA11': wins, 'passa_tudo': all(checks.values())})
vd = pd.DataFrame(verdict)
vd.to_csv(os.path.join(OUT, 'veredito_pesquisa_longa.csv'), index=False)
print(vd.T.to_string())
print(tab[['periodo', 'custo', 'label', 'total', 'cagr', 'sharpe_exc_cdi', 'maxdd', 'n_periods']].to_string(index=False, float_format=lambda x: f'{x:.3f}'))
