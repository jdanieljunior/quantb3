"""
QuantB3 — Configurações Centrais
=================================
Parâmetros oficiais alinhados ao Memorial LightGBM v2.1
NUNCA alterar sem atualizar o memorial correspondente.
"""

import os
try:
    from dotenv import load_dotenv
except ImportError:  # Permite testes puros quando as variáveis já vêm do ambiente.
    def load_dotenv() -> bool:
        return False

load_dotenv()

# =============================================================================
# CAPITAL E CARTEIRA
# =============================================================================
CAPITAL = 2000.0

# Carteira enxuta configurável. Os padrões reproduzem o comportamento de produção
# (8 posições, banda 4, peso igual). Alterar por variável de ambiente só com
# medição de turnover e custo; ver docs/CARTEIRA_CONFIGURAVEL.md.
N_POSITIONS = int(os.getenv("N_POSITIONS", "8"))
# Banda de troca: um nome da carteira só sai se cair para o posto N + banda.
# 0 = top-N puro (sem histerese).
PORTFOLIO_BAND = int(os.getenv("PORTFOLIO_BAND", "4"))
# "equal": peso igual. "inv_vol": peso proporcional a 1/volatilidade (21 pregões).
PORTFOLIO_WEIGHTING = os.getenv("PORTFOLIO_WEIGHTING", "equal").strip().lower()
if PORTFOLIO_WEIGHTING not in ("equal", "inv_vol"):
    raise ValueError(f"PORTFOLIO_WEIGHTING inválido: {PORTFOLIO_WEIGHTING!r} (use equal ou inv_vol)")
if N_POSITIONS < 1:
    raise ValueError(f"N_POSITIONS deve ser >= 1, recebido {N_POSITIONS}")
if PORTFOLIO_BAND < 0:
    raise ValueError(f"PORTFOLIO_BAND deve ser >= 0, recebido {PORTFOLIO_BAND}")

# =============================================================================
# MODELO LGBM (Memorial v2.1 — CONGELADO)
# =============================================================================
FORWARD_DAYS = 10
TRAIN_MIN_DAYS = 378
LIQ_PERCENTILE = 0.10
STICKY_BUFFER = PORTFOLIO_BAND  # mesma banda de troca usada pelo modelo de produção

LGBM_PARAMS = dict(
    n_estimators=150,
    max_depth=3,
    learning_rate=0.03,
    subsample=0.7,
    colsample_bytree=0.7,
    reg_alpha=0.5,
    reg_lambda=2.0,
    min_child_samples=50,
    random_state=42,
    verbosity=-1,
)

FEATURE_NAMES = [
    "mom_5", "mom_10", "mom_21", "mom_42", "mom_63", "mom_accel",
    "vol_10", "vol_21", "mom_vol_adj",
    "vol_rel", "vol_trend",
    "dist_high_63", "dist_low_63", "price_pos_63",
    "excesso_10", "excesso_21",
    "rsi_14", "rev_5",
]

# Features do IBRX Model Watch. Permanecem desativadas até que exista uma base
# histórica validada e a comparação temporal fora da amostra seja aprovada.
ENABLE_MARKET_EVENT_FEATURES = os.getenv("ENABLE_MARKET_EVENT_FEATURES", "false").lower() == "true"

# =============================================================================
# GESTÃO DE RISCO (Memorial v2.1 — CONGELADO)
# =============================================================================
STOP_PCT = -0.05
TAKE_RR = 2.5

# =============================================================================
# EXECUÇÃO SIMULADA (Memorial v2.1 — CONGELADO)
# =============================================================================
SLIPPAGE_ENTRY = 0.0005
SLIPPAGE_STOP = 0.0010
SLIPPAGE_TAKE = 0.0005
COST_PCT = 0.0003  # emolumentos B3
ORDER_CASH_BUFFER_PCT = 0.01  # margem na projeção; não garante o preço do pregão seguinte

# =============================================================================
# CALENDÁRIO OPERACIONAL
# =============================================================================
REBALANCE_WEEKDAY = 0   # segunda-feira
EXECUTION_WEEKDAY = 1   # terça-feira
RECONCILE_WEEKDAY = 2   # quarta-feira

# =============================================================================
# BENCHMARKS E UNIVERSO
# =============================================================================
BENCHMARKS = ["BOVA11.SA", "SMAL11.SA", "^BVSP"]
BOVA_TICKER = "BOVA11.SA"
MIN_OBS_PCT = 0.70  # mínimo de 70% de observações para incluir ticker

# =============================================================================
# BANCO DE DADOS (Supabase)
# =============================================================================
DATABASE_URL = os.getenv("DATABASE_URL", "")

# =============================================================================
# NOTIFICAÇÕES
# =============================================================================
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

EMAIL_PROVIDER = os.getenv("EMAIL_PROVIDER", "brevo")
EMAIL_API_KEY = os.getenv("EMAIL_API_KEY", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", "")
EMAIL_TO = os.getenv("EMAIL_TO", "")
EMAIL_SMTP_HOST = os.getenv("EMAIL_SMTP_HOST", "smtp.mail.yahoo.com")
EMAIL_SMTP_PORT = int(os.getenv("EMAIL_SMTP_PORT", "465"))
EMAIL_SMTP_PASSWORD = os.getenv("EMAIL_SMTP_PASSWORD", "")

# =============================================================================
# AUTENTICAÇÃO DO DASHBOARD
# =============================================================================
DASHBOARD_PASSWORD_HASH = os.getenv("DASHBOARD_PASSWORD_HASH", "")

# =============================================================================
# AMBIENTE
# =============================================================================
ENV = os.getenv("ENV", "development")
IS_PRODUCTION = ENV == "production"

# =============================================================================
# DADOS
# =============================================================================
CSV_PATH = os.getenv("CSV_PATH", "cotacoes_ibrx_ohlcv_completo.csv")
YFINANCE_RETRY_ATTEMPTS = 3
YFINANCE_RETRY_DELAY = 5  # segundos
YFINANCE_TIMEOUT = 15  # segundos por ativo
# Ativos sem histórico completo por execução. Mantém a carga inicial dentro
# do tempo do GitHub Actions; pode ser aumentado por variável de ambiente.
YFINANCE_INITIAL_TICKERS_PER_RUN = int(os.getenv("INITIAL_TICKERS_PER_RUN", "4"))

# Ativos que o Yahoo Finance retornou como indisponíveis na coleta de 2026-08-10.
# Mantenha-os fora das consultas até que a fonte volte a fornecer cotações.
YFINANCE_TICKER_BLACKLIST = frozenset({
    "AZUL4.SA", "BRFS3.SA", "CCRO3.SA", "CIEL3.SA", "CPLE6.SA",
    "CRFB3.SA", "ELET3.SA", "ELET6.SA", "EMBR3.SA", "GOLL4.SA",
    "JBSS3.SA",
    # TEMPORÁRIO (2026-12-13): RAIZ4.SA com série quebrada (0,25 -> 17,5,
    # fator 70) e sem fechamento desde 05/12. Fora da coleta para que o lote
    # de segunda-feira não congele. Reverter após verificar o histórico.
    "RAIZ4.SA",
})

# =============================================================================
# SIMULAÇÃO
# =============================================================================
MONTE_CARLO_SEEDS = list(range(50))  # 50 seeds para Monte Carlo
SIMULATION_LABEL = "OPERAÇÃO SIMULADA — SEM CAPITAL REAL"
