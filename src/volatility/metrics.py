"""Métricas de acurácia de volatilidade e teste de Diebold-Mariano."""
from __future__ import annotations

import numpy as np
from scipy import stats


def qlike(realized_var, forecast_var):
    """QLIKE em variância: r - ln r - 1, com r = RV / F. Zero se previsão perfeita."""
    r = np.asarray(realized_var, dtype=float) / np.asarray(forecast_var, dtype=float)
    return r - np.log(r) - 1.0


def log_mse(realized_var, forecast_var):
    """Erro quadrático em log da variância."""
    return (np.log(np.asarray(realized_var, float)) - np.log(np.asarray(forecast_var, float))) ** 2


def diebold_mariano(loss_a, loss_b, lag: int):
    """DM de perda média de A menos B (uma observação por data).

    Retorna (estatística, p unilateral de que A é melhor, ou seja, média de d < 0).
    Variância de Newey-West com ``lag`` defasagens.
    """
    d = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    d = d[~np.isnan(d)]
    n = len(d)
    if n < 10:
        return float("nan"), float("nan")
    dbar = d.mean()
    gamma0 = np.dot(d - dbar, d - dbar) / n
    var = gamma0
    for k in range(1, lag + 1):
        w = 1 - k / (lag + 1)
        gk = np.dot(d[k:] - dbar, d[:-k] - dbar) / n
        var += 2 * w * gk
    se = np.sqrt(var / n)
    if se == 0:
        return float("nan"), float("nan")
    stat = dbar / se
    return float(stat), float(stats.norm.cdf(stat))


def mincer_zarnowitz(realized_var, forecast_var):
    """Regressão RV = a + b F. Retorna (a, b, R²)."""
    y = np.asarray(realized_var, float)
    x = np.asarray(forecast_var, float)
    X = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    yhat = X @ coef
    ss_res = np.sum((y - yhat) ** 2)
    ss_tot = np.sum((y - y.mean()) ** 2)
    return float(coef[0]), float(coef[1]), float(1 - ss_res / ss_tot)
