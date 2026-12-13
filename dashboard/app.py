"""
QuantB3 — Dashboard Streamlit
Cockpit quantitativo para acompanhamento da simulação.

Deploy: Streamlit Community Cloud
Autenticação: senha e OAuth do GitHub via st.secrets
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import secrets
import sys
import time
from datetime import date, timedelta
from typing import Optional
from urllib.parse import urlencode

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

# Adiciona o diretório raiz ao path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import (
    CAPITAL,
    N_POSITIONS,
    SIMULATION_LABEL,
    STOP_PCT,
    TAKE_RR,
)

# =============================================================================
# CONFIGURAÇÃO DA PÁGINA
# =============================================================================

st.set_page_config(
    page_title="QuantB3 | Cockpit Quantitativo",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# CSS customizado
st.markdown("""
<style>
    /* Fonte e cores */
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Inter:wght@300;400;500;600;700&display=swap');

    .main { background-color: #0a0e1a; }
    .stApp { background-color: #0a0e1a; }

    /* Cards de métricas */
    .metric-card {
        background: linear-gradient(135deg, #111827 0%, #1a2332 100%);
        border: 1px solid #1e3a5f;
        border-radius: 8px;
        padding: 1.2rem;
        margin: 0.3rem 0;
    }

    .metric-label {
        font-family: 'Inter', sans-serif;
        font-size: 0.75rem;
        font-weight: 500;
        color: #6b7280;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        margin-bottom: 0.3rem;
    }

    .metric-value {
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.6rem;
        font-weight: 600;
        color: #e2e8f0;
    }

    .metric-delta-pos { color: #10b981; font-size: 0.85rem; }
    .metric-delta-neg { color: #ef4444; font-size: 0.85rem; }

    /* Badges de ação */
    .badge-buy {
        background: #064e3b;
        color: #6ee7b7;
        padding: 2px 8px;
        border-radius: 4px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .badge-sell {
        background: #450a0a;
        color: #fca5a5;
        padding: 2px 8px;
        border-radius: 4px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .badge-hold {
        background: #1e3a5f;
        color: #93c5fd;
        padding: 2px 8px;
        border-radius: 4px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .badge-out {
        background: #1f2937;
        color: #9ca3af;
        padding: 2px 8px;
        border-radius: 4px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        font-weight: 600;
    }

    /* Simulação banner */
    .sim-banner {
        background: linear-gradient(90deg, #1a1a2e 0%, #16213e 100%);
        border-left: 4px solid #f59e0b;
        padding: 0.6rem 1rem;
        border-radius: 0 6px 6px 0;
        font-family: 'Inter', sans-serif;
        font-size: 0.8rem;
        color: #fbbf24;
        margin-bottom: 1rem;
    }

    /* Tabelas */
    .stDataFrame { border-radius: 8px; overflow: hidden; }

    /* Sidebar */
    .css-1d391kg { background-color: #0f172a; }

    /* Títulos de seção */
    .section-title {
        font-family: 'Inter', sans-serif;
        font-size: 0.7rem;
        font-weight: 600;
        color: #4b5563;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        padding: 0.5rem 0;
        border-bottom: 1px solid #1e293b;
        margin-bottom: 1rem;
    }

    /* Login */
    .login-container {
        max-width: 400px;
        margin: 5rem auto;
        padding: 2rem;
        background: #111827;
        border: 1px solid #1e3a5f;
        border-radius: 12px;
    }
</style>
""", unsafe_allow_html=True)


# =============================================================================
# AUTENTICAÇÃO
# =============================================================================

def _get_secret(name: str) -> str:
    """Obtém segredo do Streamlit Cloud ou de variável de ambiente local."""
    try:
        value = st.secrets.get(name, "")
    except Exception:
        value = ""
    return str(value or os.getenv(name, "")).strip()


def _github_state(state_secret: str) -> str:
    """Gera state assinado, de curta duração, para impedir callbacks forjados."""
    payload = f"{int(time.time())}.{secrets.token_urlsafe(24)}"
    signature = hmac.new(
        state_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    encoded = base64.urlsafe_b64encode(
        f"{payload}.{signature}".encode("utf-8")
    ).decode("ascii")
    return encoded.rstrip("=")


def _valid_github_state(state: str, state_secret: str) -> bool:
    """Valida a assinatura e a validade de dez minutos do state OAuth."""
    try:
        padded = state + "=" * (-len(state) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        payload, received_signature = decoded.rsplit(".", 1)
        timestamp_str, _nonce = payload.split(".", 1)
        timestamp = int(timestamp_str)
        expected_signature = hmac.new(
            state_secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        age_seconds = time.time() - timestamp
        return (
            -60 <= age_seconds <= 600
            and hmac.compare_digest(received_signature, expected_signature)
        )
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return False


def _clear_oauth_query_params() -> None:
    """Remove code/state da URL após o callback, evitando reuso acidental."""
    st.query_params.clear()


def _complete_github_login(config: dict[str, str]) -> bool:
    """Troca o código OAuth por identidade GitHub sem armazenar o token."""
    query = st.query_params
    code = str(query.get("code", ""))
    state = str(query.get("state", ""))

    if not code:
        if query.get("error"):
            _clear_oauth_query_params()
            st.warning("O login com GitHub foi cancelado.")
        return False

    if not state or not _valid_github_state(state, config["state_secret"]):
        _clear_oauth_query_params()
        st.error("Não foi possível validar o retorno do login GitHub. Tente novamente.")
        return False

    try:
        token_response = requests.post(
            "https://github.com/login/oauth/access_token",
            data={
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "code": code,
                "redirect_uri": config["redirect_uri"],
            },
            headers={"Accept": "application/json"},
            timeout=15,
        )
        token_response.raise_for_status()
        access_token = token_response.json().get("access_token", "")
        if not access_token:
            raise ValueError("GitHub não retornou um token de acesso.")

        profile_response = requests.get(
            "https://api.github.com/user",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
            },
            timeout=15,
        )
        profile_response.raise_for_status()
        github_login = str(profile_response.json().get("login", "")).strip()
        if not github_login:
            raise ValueError("Não foi possível identificar a conta GitHub.")
    except (requests.RequestException, ValueError) as exc:
        _clear_oauth_query_params()
        st.error(f"Não foi possível concluir o login GitHub: {exc}")
        return False

    allowed_logins = {
        login.strip().lower()
        for login in config["allowed_logins"].split(",")
        if login.strip()
    }
    if github_login.lower() not in allowed_logins:
        _clear_oauth_query_params()
        st.error("Esta conta GitHub não está autorizada a acessar o dashboard.")
        return False

    st.session_state.authenticated = True
    st.session_state.authenticated_user = github_login
    st.session_state.authentication_method = "github"
    _clear_oauth_query_params()
    st.rerun()
    return True


def check_authentication() -> bool:
    """Autentica por GitHub OAuth ou, como contingência, por senha local."""

    def _hash(password: str) -> str:
        return hashlib.sha256(password.encode()).hexdigest()

    stored_hash = _get_secret("DASHBOARD_PASSWORD_HASH")
    github_config = {
        "client_id": _get_secret("GITHUB_OAUTH_CLIENT_ID"),
        "client_secret": _get_secret("GITHUB_OAUTH_CLIENT_SECRET"),
        "state_secret": _get_secret("GITHUB_OAUTH_STATE_SECRET"),
        "redirect_uri": _get_secret("GITHUB_OAUTH_REDIRECT_URI"),
        "allowed_logins": _get_secret("GITHUB_OAUTH_ALLOWED_LOGINS"),
    }
    github_enabled = all(github_config.values())

    if not stored_hash and not github_enabled:
        # Sem método configurado: acesso livre apenas no ambiente de desenvolvimento.
        return True

    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if st.session_state.authenticated:
        return True

    if github_enabled and _complete_github_login(github_config):
        return True

    # Tela de login
    st.markdown("""
    <div style='text-align:center; padding: 3rem 0 1rem 0;'>
        <div style='font-family: JetBrains Mono, monospace; font-size: 2rem;
                    font-weight: 600; color: #e2e8f0; letter-spacing: -0.02em;'>
            QUANT<span style='color: #3b82f6;'>B3</span>
        </div>
        <div style='font-family: Inter, sans-serif; font-size: 0.8rem;
                    color: #4b5563; margin-top: 0.3rem; letter-spacing: 0.1em;
                    text-transform: uppercase;'>
            Cockpit Quantitativo
        </div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("---")
        if github_enabled:
            authorize_url = "https://github.com/login/oauth/authorize?" + urlencode(
                {
                    "client_id": github_config["client_id"],
                    "redirect_uri": github_config["redirect_uri"],
                    "scope": "read:user",
                    "state": _github_state(github_config["state_secret"]),
                }
            )
            st.link_button(
                "Entrar com GitHub",
                authorize_url,
                use_container_width=True,
                type="primary",
            )

        if stored_hash:
            if github_enabled:
                st.caption("ou use a senha de contingência")
            password = st.text_input(
                "Senha de acesso",
                type="password",
                placeholder="Digite sua senha...",
                key="login_password",
            )
            if st.button("Entrar com senha", use_container_width=True):
                if _hash(password) == stored_hash:
                    st.session_state.authenticated = True
                    st.session_state.authenticated_user = ""
                    st.session_state.authentication_method = "password"
                    st.rerun()
                else:
                    st.error("Senha incorreta")

    return False


# =============================================================================
# FUNÇÕES DE DADOS (com cache)
# =============================================================================

@st.cache_data(ttl=300)  # Cache por 5 minutos
def load_equity_curve() -> pd.DataFrame:
    """Carrega curva de equity do banco."""
    try:
        from src.db.repositories import get_equity_curve
        df = get_equity_curve()
        return df
    except Exception as e:
        st.warning(f"Erro ao carregar equity: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=300)
def load_current_positions() -> list:
    """Carrega posições atuais."""
    try:
        from src.db.repositories import get_current_positions
        return get_current_positions()
    except Exception as e:
        st.warning(f"Erro ao carregar posições: {e}")
        return []


@st.cache_data(ttl=300)
def load_latest_signals() -> list:
    """Carrega sinais mais recentes."""
    try:
        from src.db.repositories import get_latest_signal_date, get_signals
        latest_date = get_latest_signal_date()
        if latest_date:
            return get_signals(latest_date)
        return []
    except Exception as e:
        st.warning(f"Erro ao carregar sinais: {e}")
        return []


@st.cache_data(ttl=300)
def load_recent_orders(days: int = 14, status: Optional[str] = None) -> list:
    """Carrega ordens recentes."""
    try:
        from src.db.repositories import get_orders
        start = date.today() - timedelta(days=days)
        return get_orders(start_date=start, status=status)
    except Exception as e:
        st.warning(f"Erro ao carregar ordens: {e}")
        return []


@st.cache_data(ttl=300)
def load_filled_orders() -> list:
    """Carrega todo o histórico de ordens efetivamente executadas."""
    try:
        from src.db.repositories import get_orders
        return get_orders(status="FILLED")
    except Exception as e:
        st.warning(f"Erro ao carregar operações executadas: {e}")
        return []


@st.cache_data(ttl=300)
def load_ticker_prices(ticker: str) -> pd.DataFrame:
    """Carrega a série de fechamentos de um único ativo."""
    try:
        from src.db.repositories import get_prices
        return get_prices(tickers=[ticker])
    except Exception as e:
        st.warning(f"Erro ao carregar preços de {ticker}: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=300)
def load_recent_runs(limit: int = 20) -> list:
    """Carrega histórico de jobs."""
    try:
        from src.db.repositories import get_runs
        return get_runs(limit=limit)
    except Exception as e:
        st.warning(f"Erro ao carregar runs: {e}")
        return []


@st.cache_data(ttl=120)
def load_operational_health() -> dict:
    """Consolida datas, execuções e verificações de coerência da operação."""
    try:
        from src.db.repositories import (
            get_equity_curve,
            get_latest_price_date,
            get_latest_signal_date,
            get_orders,
            get_runs,
        )
        from src.execution.ledger import rebuild_portfolio_from_orders

        equity = get_equity_curve()
        positions = load_current_positions()
        filled = get_orders(status="FILLED")
        pending = get_orders(status="PENDING")
        alerts = []
        latest_equity = equity.iloc[-1].to_dict() if not equity.empty else {}

        if positions and not latest_equity:
            alerts.append(("critical", "Há posições abertas, mas não há snapshot de patrimônio."))
        if latest_equity and abs(
            float(latest_equity.get("equity", 0))
            - float(latest_equity.get("cash", 0))
            - float(latest_equity.get("pos_value", 0))
        ) > 0.02:
            alerts.append(("critical", "O snapshot de patrimônio não fecha com caixa + posições."))

        try:
            ledger_cash, ledger_positions, warnings = rebuild_portfolio_from_orders(filled)
            snapshot_qty = {p["ticker"]: int(p["qty"]) for p in positions}
            ledger_qty = {ticker: int(pos["qty"]) for ticker, pos in ledger_positions.items()}
            if snapshot_qty != ledger_qty:
                alerts.append(("warning", "As quantidades do snapshot diferem do razão de ordens executadas."))
            if ledger_cash < -0.02:
                alerts.append(("critical", "O razão calculou caixa negativo; a reconciliação deve ser revisada."))
            for warning in warnings:
                alerts.append(("warning", str(warning)))
        except Exception as exc:
            alerts.append(("critical", f"Não foi possível validar o razão: {exc}"))

        if pending:
            dates = [o.get("signal_date") or o.get("exec_date") for o in pending]
            oldest = min((item for item in dates if item), default=None)
            if oldest and (date.today() - pd.Timestamp(oldest).date()).days > 3:
                alerts.append(("warning", f"Há {len(pending)} ordem(ns) pendente(s) há mais de 3 dias."))

        latest_price = get_latest_price_date()
        latest_equity_date = latest_equity.get("date")
        latest_equity_day = pd.Timestamp(latest_equity_date).date() if latest_equity_date else None
        if positions and latest_price and latest_equity_day and latest_equity_day < latest_price:
            alerts.append(("warning", "Os preços são mais recentes que o snapshot de patrimônio."))

        return {
            "latest_price": latest_price,
            "latest_signal": get_latest_signal_date(),
            "latest_equity_date": latest_equity_date,
            "latest_equity": latest_equity,
            "runs": get_runs(limit=40),
            "pending": pending,
            "alerts": alerts,
        }
    except Exception as exc:
        return {"alerts": [("critical", f"Não foi possível carregar a saúde operacional: {exc}")]}


@st.cache_data(ttl=60)
def load_current_prices(tickers: list) -> dict:
    """Carrega preços atuais via yfinance."""
    if not tickers:
        return {}
    try:
        import yfinance as yf
        data = yf.download(
            tickers,
            period="2d",
            auto_adjust=True,
            progress=False,
        )
        if data.empty:
            return {}
        if isinstance(data.columns, pd.MultiIndex):
            closes = data["Close"].iloc[-1]
        else:
            closes = data["Close"]
        return closes.to_dict()
    except Exception:
        return {}


# =============================================================================
# COMPONENTES DE UI
# =============================================================================

def render_metric_card(label: str, value: str, delta: Optional[str] = None, delta_positive: bool = True):
    """Renderiza um card de métrica."""
    delta_html = ""
    if delta:
        cls = "metric-delta-pos" if delta_positive else "metric-delta-neg"
        icon = "▲" if delta_positive else "▼"
        delta_html = f'<div class="{cls}">{icon} {delta}</div>'

    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-label">{label}</div>
        <div class="metric-value">{value}</div>
        {delta_html}
    </div>
    """, unsafe_allow_html=True)


def render_action_badge(action: str) -> str:
    """Retorna HTML de badge para ação."""
    cls_map = {
        "BUY": "badge-buy",
        "SELL": "badge-sell",
        "HOLD": "badge-hold",
        "OUT": "badge-out",
        "STOP": "badge-sell",
        "TAKE": "badge-buy",
    }
    cls = cls_map.get(action, "badge-out")
    return f'<span class="{cls}">{action}</span>'


def format_currency(value: float) -> str:
    """Formata valor como moeda brasileira."""
    prefix = "-R$ " if value < 0 else "R$ "
    formatted = f"{abs(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{prefix}{formatted}"


def format_pct(value: float) -> str:
    """Formata valor como percentual."""
    return f"{value:+.2f}%"


def _format_date(value) -> str:
    """Formata datas vindas do banco sem quebrar a interface em valores nulos."""
    if not value:
        return "—"
    try:
        return pd.Timestamp(value).strftime("%d/%m/%Y")
    except Exception:
        return str(value)


# =============================================================================
# PÁGINAS DO DASHBOARD
# =============================================================================

def page_home():
    """Página inicial — resumo geral."""
    st.markdown('<div class="sim-banner">⚠️  OPERAÇÃO SIMULADA — SEM CAPITAL REAL</div>', unsafe_allow_html=True)

    # Carrega dados
    equity_df = load_equity_curve()
    positions = load_current_positions()
    signals = load_latest_signals()

    # Métricas principais
    col1, col2, col3, col4 = st.columns(4)

    if not equity_df.empty:
        last = equity_df.iloc[-1]
        equity = last["equity"]
        cash = last["cash"]
        pos_value = last["pos_value"]
        n_pos = last.get("n_positions", len(positions))

        # Atualiza o valor do patrimônio com cotações correntes. O snapshot
        # histórico continua sendo usado apenas para a curva de equity.
        if positions:
            current_prices = load_current_prices([p["ticker"] for p in positions])
            live_pos_value = sum(
                p["qty"] * current_prices.get(p["ticker"], p.get("avg_price", 0))
                for p in positions
            )
            if live_pos_value > 0:
                pos_value = live_pos_value
                equity = cash + pos_value

        # Variação desde início
        first_equity = equity_df.iloc[0]["equity"]
        total_ret = (equity / first_equity - 1) * 100
        ret_positive = total_ret >= 0

        # Variação semanal
        week_ago = equity_df[equity_df["date"] <= (pd.Timestamp.now() - pd.Timedelta(days=7))]
        if not week_ago.empty:
            week_ret = (equity / week_ago.iloc[-1]["equity"] - 1) * 100
        else:
            week_ret = 0.0

        with col1:
            render_metric_card(
                "Patrimônio Total",
                format_currency(equity),
                format_pct(total_ret),
                ret_positive,
            )
        with col2:
            render_metric_card("Caixa Disponível", format_currency(cash))
        with col3:
            render_metric_card("Em Posições", format_currency(pos_value))
        with col4:
            render_metric_card(
                "Posições Ativas",
                str(int(n_pos)),
                f"{format_pct(week_ret)} (7d)",
                week_ret >= 0,
            )
    else:
        with col1:
            render_metric_card("Patrimônio Total", format_currency(CAPITAL), "Início da simulação")
        with col2:
            render_metric_card("Caixa Disponível", format_currency(CAPITAL))
        with col3:
            render_metric_card("Em Posições", "R$ 0,00")
        with col4:
            render_metric_card("Posições Ativas", "0")

    st.markdown("---")

    # Equity curve
    col_chart, col_signals = st.columns([3, 2])

    with col_chart:
        st.markdown('<div class="section-title">Curva de Patrimônio</div>', unsafe_allow_html=True)

        if not equity_df.empty and len(equity_df) > 1:
            fig = go.Figure()

            # Linha de equity
            fig.add_trace(go.Scatter(
                x=equity_df["date"],
                y=equity_df["equity"],
                mode="lines",
                name="QuantB3",
                line=dict(color="#3b82f6", width=2),
                fill="tozeroy",
                fillcolor="rgba(59, 130, 246, 0.08)",
            ))

            # Linha de capital inicial
            fig.add_hline(
                y=CAPITAL,
                line_dash="dash",
                line_color="#374151",
                annotation_text=f"Capital inicial: {format_currency(CAPITAL)}",
                annotation_font_color="#6b7280",
            )

            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(family="Inter", color="#9ca3af", size=11),
                xaxis=dict(
                    gridcolor="#1e293b",
                    showgrid=True,
                    zeroline=False,
                ),
                yaxis=dict(
                    gridcolor="#1e293b",
                    showgrid=True,
                    zeroline=False,
                    tickprefix="R$ ",
                    tickformat=",.0f",
                ),
                legend=dict(
                    bgcolor="rgba(0,0,0,0)",
                    bordercolor="#1e293b",
                ),
                margin=dict(l=0, r=0, t=10, b=0),
                height=280,
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Aguardando dados de equity. O gráfico aparecerá após o primeiro ciclo operacional.")

    with col_signals:
        st.markdown('<div class="section-title">Último Sinal Gerado</div>', unsafe_allow_html=True)

        if signals:
            from src.db.repositories import get_latest_signal_date
            latest_date = get_latest_signal_date()
            if latest_date:
                st.caption(f"Data: {latest_date.strftime('%d/%m/%Y')}")

            top_signals = [s for s in signals if s.get("action") in ("BUY", "HOLD")][:8]

            for sig in top_signals:
                col_a, col_b, col_c = st.columns([2, 1, 1])
                with col_a:
                    st.markdown(f"**{sig['ticker']}**")
                with col_b:
                    st.markdown(render_action_badge(sig.get("action", "OUT")), unsafe_allow_html=True)
                with col_c:
                    score = sig.get("score", 0)
                    st.caption(f"{score:.3f}")
        else:
            st.info("Nenhum sinal disponível ainda.")


def page_operation():
    """Exibe a saúde da operação, calendário e alertas de consistência."""
    st.markdown('<div class="section-title">Monitoramento Operacional</div>', unsafe_allow_html=True)
    health = load_operational_health()
    alerts = health.get("alerts", [])

    if alerts:
        for severity, message in alerts:
            if severity == "critical":
                st.error(f"Inconsistência crítica: {message}")
            else:
                st.warning(message)
    else:
        st.success("Razão, snapshots e dados operacionais estão consistentes.")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card("Último preço", _format_date(health.get("latest_price")))
    with col2:
        render_metric_card("Último patrimônio", _format_date(health.get("latest_equity_date")))
    with col3:
        render_metric_card("Último sinal", _format_date(health.get("latest_signal")))
    with col4:
        render_metric_card("Ordens pendentes", str(len(health.get("pending", []))))

    st.markdown("---")
    col_calendar, col_runs = st.columns([1, 2])
    with col_calendar:
        st.markdown('<div class="section-title">Próximas Etapas</div>', unsafe_allow_html=True)
        from src.jobs.trading_calendar import is_b3_trading_day, is_first_b3_trading_day_of_week, next_b3_trading_day

        today = date.today()
        next_day = today if is_b3_trading_day(today) else next_b3_trading_day(today)
        signal_day = next_day
        while not is_first_b3_trading_day_of_week(signal_day):
            signal_day = next_b3_trading_day(signal_day)
        execution_day = next_b3_trading_day(signal_day)
        reconcile_day = next_b3_trading_day(execution_day)
        st.caption("Agenda baseada em pregões B3, incluindo feriados.")
        st.write(f"**Geração de sinais:** {_format_date(signal_day)}")
        st.write(f"**Negociação de ordens:** {_format_date(execution_day)}")
        st.write(f"**Reconciliação:** {_format_date(reconcile_day)}")
        st.write("**Preços e patrimônio:** todo pregão, após o fechamento")

    with col_runs:
        st.markdown('<div class="section-title">Última Execução por Processo</div>', unsafe_allow_html=True)
        labels = {
            "monday": "GeracaoSinais",
            "tuesday": "NegociacaoOrdens",
            "wednesday": "ReconciliacaoCarteira",
            "daily_prices": "PrecosDiarios",
        }
        latest_runs = {}
        for run in health.get("runs", []):
            latest_runs.setdefault(run.get("job", ""), run)
        rows = []
        for job, label in labels.items():
            run = latest_runs.get(job, {})
            rows.append({
                "Processo": label,
                "Início": _format_date(run.get("started_at")),
                "Status": run.get("status", "sem registro"),
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def page_portfolio():
    """Página de carteira atual."""
    st.markdown('<div class="sim-banner">⚠️  OPERAÇÃO SIMULADA — SEM CAPITAL REAL</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Carteira Atual</div>', unsafe_allow_html=True)

    positions = load_current_positions()

    if not positions:
        st.info("Nenhuma posição aberta no momento.")
        return

    # Carrega preços atuais
    tickers = [p["ticker"] for p in positions]
    current_prices = load_current_prices(tickers)

    # Monta DataFrame
    rows = []
    total_value = 0.0
    total_cost = 0.0

    for pos in positions:
        ticker = pos["ticker"]
        qty = pos["qty"]
        avg_price = pos.get("avg_price", 0)
        stop = pos.get("stop_price", 0) or 0
        take = pos.get("take_price", 0) or 0

        current = current_prices.get(ticker, avg_price)
        value = qty * current
        cost_basis = qty * avg_price
        pl = value - cost_basis
        pl_pct = (current / avg_price - 1) * 100 if avg_price > 0 else 0

        total_value += value
        total_cost += cost_basis

        rows.append({
            "Ticker": ticker,
            "Qtd": qty,
            "P. Médio": avg_price,
            "P. Atual": current,
            "Valor": value,
            "P&L (R$)": pl,
            "P&L (%)": pl_pct,
            "Stop": stop,
            "Take": take,
        })

    df = pd.DataFrame(rows)

    # Formata para exibição
    def color_pl(val):
        if isinstance(val, (int, float)):
            color = "#10b981" if val >= 0 else "#ef4444"
            return f"color: {color}"
        return ""

    styled = df.style.map(color_pl, subset=["P&L (R$)", "P&L (%)"]).format({
        "P. Médio": "R$ {:.2f}",
        "P. Atual": "R$ {:.2f}",
        "Valor": "R$ {:.2f}",
        "P&L (R$)": "R$ {:.2f}",
        "P&L (%)": "{:.2f}%",
        "Stop": "R$ {:.2f}",
        "Take": "R$ {:.2f}",
    })

    st.dataframe(styled, use_container_width=True, hide_index=True)

    # Resumo
    total_pl = total_value - total_cost
    total_pl_pct = (total_value / total_cost - 1) * 100 if total_cost > 0 else 0

    col1, col2, col3 = st.columns(3)
    with col1:
        render_metric_card("Valor Total em Posições", format_currency(total_value))
    with col2:
        render_metric_card(
            "P&L Não Realizado",
            format_currency(total_pl),
            format_pct(total_pl_pct),
            total_pl >= 0,
        )
    with col3:
        render_metric_card("Número de Posições", str(len(positions)))

    st.markdown("---")
    st.markdown('<div class="section-title">Risco e Concentração</div>', unsafe_allow_html=True)
    equity_df = load_equity_curve()
    latest_cash = float(equity_df.iloc[-1]["cash"]) if not equity_df.empty else 0.0
    df["Peso (%)"] = df["Valor"] / total_value * 100 if total_value else 0.0
    df["Risco até Stop"] = [
        max((row["P. Atual"] - row["Stop"]) * row["Qtd"], 0.0)
        for _, row in df.iterrows()
    ]
    max_weight = float(df["Peso (%)"].max()) if not df.empty else 0.0
    stop_risk = float(df["Risco até Stop"].sum())
    total_equity = total_value + latest_cash
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card("Maior concentração", format_pct(max_weight))
    with col2:
        render_metric_card("Risco até stops", format_currency(stop_risk))
    with col3:
        risk_pct = stop_risk / total_equity * 100 if total_equity else 0.0
        render_metric_card("Risco / patrimônio", format_pct(risk_pct))
    with col4:
        cash_pct = latest_cash / total_equity * 100 if total_equity else 0.0
        render_metric_card("Caixa", format_pct(cash_pct))

    risk_table = df[["Ticker", "Valor", "Peso (%)", "Stop", "Risco até Stop"]].sort_values("Peso (%)", ascending=False)
    st.dataframe(
        risk_table.style.format({
            "Valor": "R$ {:.2f}", "Peso (%)": "{:.2f}%", "Stop": "R$ {:.2f}",
            "Risco até Stop": "R$ {:.2f}",
        }),
        use_container_width=True,
        hide_index=True,
    )

    # Gráfico de alocação
    if rows:
        st.markdown("---")
        st.markdown('<div class="section-title">Alocação por Ativo</div>', unsafe_allow_html=True)

        fig = px.pie(
            df,
            values="Valor",
            names="Ticker",
            color_discrete_sequence=px.colors.sequential.Blues_r,
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Inter", color="#9ca3af"),
            legend=dict(bgcolor="rgba(0,0,0,0)"),
            margin=dict(l=0, r=0, t=10, b=0),
            height=300,
        )
        st.plotly_chart(fig, use_container_width=True)


def page_signals():
    """Página de sinais semanais."""
    st.markdown('<div class="sim-banner">⚠️  OPERAÇÃO SIMULADA — SEM CAPITAL REAL</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Sinais da Semana</div>', unsafe_allow_html=True)

    signals = load_latest_signals()

    if not signals:
        st.info("Nenhum sinal disponível. O sistema gera sinais toda segunda-feira após o fechamento.")
        return

    from src.db.repositories import get_latest_signal_date
    latest_date = get_latest_signal_date()
    if latest_date:
        st.caption(f"Gerado em: {latest_date.strftime('%d/%m/%Y')} | Execução: {_next_weekday(latest_date, 1).strftime('%d/%m/%Y')}")

    # Separa por ação
    buy_signals = [s for s in signals if s.get("action") == "BUY"]
    sell_signals = [s for s in signals if s.get("action") == "SELL"]
    hold_signals = [s for s in signals if s.get("action") == "HOLD"]
    out_signals = [s for s in signals if s.get("action") == "OUT"]

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Comprar", len(buy_signals), delta=None)
    with col2:
        st.metric("Vender", len(sell_signals), delta=None)
    with col3:
        st.metric("Manter", len(hold_signals), delta=None)
    with col4:
        st.metric("Fora", len(out_signals), delta=None)

    st.markdown("---")

    # Tabela completa
    rows = []
    for sig in sorted(signals, key=lambda x: x.get("rank") or 999):
        rows.append({
            "Rank": sig.get("rank", "-"),
            "Ticker": sig.get("ticker", ""),
            "Ação": sig.get("action", ""),
            "Score": sig.get("score", 0),
            "Qtd Alvo": sig.get("target_qty", 0),
            "Ref (R$)": sig.get("ref_price", 0),
            "Stop (R$)": sig.get("stop_price", 0),
            "Take (R$)": sig.get("take_price", 0),
        })

    df = pd.DataFrame(rows)

    def color_action(val):
        colors = {
            "BUY": "color: #10b981; font-weight: 600",
            "SELL": "color: #ef4444; font-weight: 600",
            "HOLD": "color: #60a5fa; font-weight: 600",
            "OUT": "color: #6b7280",
        }
        return colors.get(val, "")

    styled = df.style.map(color_action, subset=["Ação"]).format({
        "Score": "{:.4f}",
        "Ref (R$)": "R$ {:.2f}",
        "Stop (R$)": "R$ {:.2f}",
        "Take (R$)": "R$ {:.2f}",
    })

    st.dataframe(styled, use_container_width=True, hide_index=True)

    with st.expander("Como interpretar estes sinais"):
        st.markdown(
            "- **Score:** pontuação relativa do modelo para o horizonte de 10 pregões; compare ativos da mesma rodada.\n"
            "- **Rank:** posição no ranking da rodada; os melhores ativos compõem a carteira-alvo.\n"
            "- **BUY / SELL:** alteração necessária para atingir a carteira-alvo. **HOLD** mantém a posição; **OUT** não faz parte da carteira-alvo.\n"
            "- **Ref., Stop e Take:** referência de preço e limites de gestão de risco usados na simulação."
        )

    # Gráfico de scores
    st.markdown("---")
    st.markdown('<div class="section-title">Scores LGBM (Top 20)</div>', unsafe_allow_html=True)

    top20 = sorted(signals, key=lambda x: -(x.get("score") or 0))[:20]
    if top20:
        df_scores = pd.DataFrame([
            {"Ticker": s["ticker"], "Score": s.get("score", 0), "Ação": s.get("action", "OUT")}
            for s in top20
        ])

        color_map = {"BUY": "#10b981", "SELL": "#ef4444", "HOLD": "#3b82f6", "OUT": "#374151"}
        df_scores["Cor"] = df_scores["Ação"].map(color_map).fillna("#374151")

        fig = go.Figure(go.Bar(
            x=df_scores["Ticker"],
            y=df_scores["Score"],
            marker_color=df_scores["Cor"],
            text=df_scores["Ação"],
            textposition="outside",
        ))
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Inter", color="#9ca3af", size=11),
            xaxis=dict(gridcolor="#1e293b"),
            yaxis=dict(gridcolor="#1e293b", title="Score LGBM"),
            margin=dict(l=0, r=0, t=30, b=0),
            height=300,
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)


def page_orders():
    """Página de histórico de ordens."""
    st.markdown('<div class="section-title">Histórico de Ordens</div>', unsafe_allow_html=True)

    col_period, col_ticker, col_side, col_status = st.columns([1.1, 1.5, 1, 1.2])
    with col_period:
        period_label = st.selectbox("Período", ["7 dias", "30 dias", "90 dias", "Todo"], index=1)
    with col_ticker:
        ticker_filter = st.text_input("Ticker", placeholder="Ex.: VALE3").strip().upper()
    with col_side:
        side_filter = st.selectbox("Lado", ["Todos", "BUY", "SELL", "STOP", "TAKE"])
    with col_status:
        status_filter = st.selectbox("Status", ["Todos", "PENDING", "FILLED", "CANCELLED"])

    days_map = {"7 dias": 7, "30 dias": 30, "90 dias": 90, "Todo": 36500}
    selected_status = None if status_filter == "Todos" else status_filter
    orders = load_recent_orders(days=days_map[period_label], status=selected_status)

    if ticker_filter:
        orders = [o for o in orders if ticker_filter in str(o.get("ticker", "")).upper()]
    if side_filter != "Todos":
        orders = [o for o in orders if o.get("side") == side_filter]

    all_orders = load_recent_orders(days=36500)
    summary = {status: sum(o.get("status") == status for o in all_orders) for status in ("PENDING", "FILLED", "CANCELLED")}
    col1, col2, col3 = st.columns(3)
    col1.metric("Pendentes", summary["PENDING"])
    col2.metric("Executadas", summary["FILLED"])
    col3.metric("Canceladas", summary["CANCELLED"])

    if not orders:
        st.info("Nenhuma ordem encontrada para os filtros selecionados.")
        return

    rows = []
    for o in orders:
        rows.append({
            "Data Sinal": o.get("signal_date", ""),
            "Data Exec.": o.get("exec_date", ""),
            "Ticker": o.get("ticker", ""),
            "Lado": o.get("side", ""),
            "Qtd": o.get("qty", 0),
            "Preço": o.get("price") or 0,
            "Custo": o.get("cost") or 0,
            "Status": o.get("status", ""),
            "Detalhe": o.get("note_id") or (
                "Aguardando execução" if o.get("status") == "PENDING" else "—"
            ),
        })

    df = pd.DataFrame(rows)

    def color_side(val):
        colors = {
            "BUY": "color: #10b981",
            "SELL": "color: #ef4444",
            "STOP": "color: #f59e0b",
            "TAKE": "color: #a78bfa",
            "PENDING": "color: #6b7280",
        }
        return colors.get(val, "")

    styled = df.style.map(color_side, subset=["Lado", "Status"]).format({
        "Preço": "R$ {:.2f}",
        "Custo": "R$ {:.4f}",
    })

    st.caption(f"{len(df)} ordem(ns) encontrada(s)")
    st.dataframe(styled, use_container_width=True, hide_index=True)


def _trade_markers(orders: list, ticker: str) -> pd.DataFrame:
    """Calcula marcadores de compra e resultado realizado de cada venda."""
    history = [
        order for order in orders
        if order.get("ticker") == ticker and order.get("exec_date") and order.get("price") is not None
    ]
    history.sort(key=lambda order: (pd.Timestamp(order["exec_date"]), order.get("id") or 0))

    qty_held = 0
    avg_cost = 0.0
    markers = []

    for order in history:
        side = str(order.get("side") or "").upper()
        qty = int(order.get("qty") or 0)
        price = float(order.get("price") or 0)
        cost = float(order.get("cost") or 0)
        if qty <= 0 or price <= 0:
            continue

        trade_date = pd.Timestamp(order["exec_date"])
        if side == "BUY":
            total_cost = qty_held * avg_cost + qty * price + cost
            qty_held += qty
            avg_cost = total_cost / qty_held
            markers.append({
                "date": trade_date,
                "kind": "Compra",
                "qty": qty,
                "price": price,
                "cost": cost,
                "pnl": None,
                "pnl_pct": None,
            })
        elif side in {"SELL", "STOP", "TAKE"}:
            sold_qty = min(qty, qty_held)
            pnl = qty * price - cost - sold_qty * avg_cost if sold_qty else None
            pnl_pct = (pnl / (sold_qty * avg_cost) * 100) if pnl is not None and avg_cost else None
            qty_held = max(qty_held - sold_qty, 0)
            if qty_held == 0:
                avg_cost = 0.0
            markers.append({
                "date": trade_date,
                "kind": "Venda com lucro" if pnl is not None and pnl >= 0 else "Venda com prejuízo",
                "qty": qty,
                "price": price,
                "cost": cost,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
            })

    return pd.DataFrame(markers)


def page_asset_history():
    """Exibe fechamento diário e negociações de um ativo já operado."""
    st.markdown('<div class="section-title">Histórico por Ativo</div>', unsafe_allow_html=True)
    filled_orders = load_filled_orders()
    current_positions = load_current_positions()
    tickers = sorted({
        str(order.get("ticker")) for order in filled_orders if order.get("ticker")
    } | {
        str(position.get("ticker")) for position in current_positions if position.get("ticker")
    })

    if not tickers:
        st.info("Nenhum ativo comprado, vendido ou presente na carteira foi encontrado.")
        return

    ticker = st.selectbox("Ativo", tickers, help="A lista contém apenas ativos operados ou ainda presentes na carteira.")
    prices = load_ticker_prices(ticker)
    if prices.empty:
        st.warning(f"Não há histórico de preços para {ticker}.")
        return

    prices = prices.sort_values("date").dropna(subset=["c"])
    markers = _trade_markers(filled_orders, ticker)
    close_by_date = prices.set_index("date")["c"]
    if not markers.empty:
        markers["close"] = markers["date"].map(close_by_date)
        markers = markers.dropna(subset=["close"])

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=prices["date"],
        y=prices["c"],
        mode="lines",
        name="Fechamento",
        line=dict(color="#60a5fa", width=2),
        hovertemplate="%{x|%d/%m/%Y}<br>Fechamento: R$ %{y:.2f}<extra></extra>",
    ))

    buys = markers[markers["kind"] == "Compra"] if not markers.empty else pd.DataFrame()
    profitable_sales = markers[markers["kind"] == "Venda com lucro"] if not markers.empty else pd.DataFrame()
    losing_sales = markers[markers["kind"] == "Venda com prejuízo"] if not markers.empty else pd.DataFrame()

    def add_trade_trace(data: pd.DataFrame, name: str, symbol: str, color: str):
        if data.empty:
            return
        pnl_text = data["pnl"].apply(lambda value: "—" if pd.isna(value) else format_currency(float(value)))
        pnl_pct_text = data["pnl_pct"].apply(lambda value: "—" if pd.isna(value) else format_pct(float(value)))
        fig.add_trace(go.Scatter(
            x=data["date"],
            y=data["close"],
            mode="markers",
            name=name,
            marker=dict(symbol=symbol, color=color, size=13, line=dict(color="#e2e8f0", width=1)),
            customdata=list(zip(data["qty"], data["price"], data["cost"], pnl_text, pnl_pct_text)),
            hovertemplate=(
                "%{x|%d/%m/%Y}<br>Qtd: %{customdata[0]}<br>Preço executado: R$ %{customdata[1]:.2f}"
                "<br>Custo: R$ %{customdata[2]:.2f}<br>Resultado: %{customdata[3]} (%{customdata[4]})<extra>" + name + "</extra>"
            ),
        ))

    add_trade_trace(buys, "Compra", "circle", "#facc15")
    add_trade_trace(profitable_sales, "Venda com lucro", "triangle-up", "#22c55e")
    add_trade_trace(losing_sales, "Venda com prejuízo", "triangle-down", "#ef4444")

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#9ca3af", size=11),
        xaxis=dict(gridcolor="#1e293b", title="Data"),
        yaxis=dict(gridcolor="#1e293b", title="Fechamento", tickprefix="R$ ", tickformat=",.2f"),
        margin=dict(l=0, r=0, t=10, b=0),
        height=520,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption("● Compra  •  ▲ Venda com lucro  •  ▼ Venda com prejuízo. O resultado e o percentual usam o preço médio imediatamente anterior à venda.")


def page_equity():
    """Página de análise de equity e performance."""
    st.markdown('<div class="section-title">Análise de Performance</div>', unsafe_allow_html=True)

    equity_df = load_equity_curve()

    if equity_df.empty or len(equity_df) < 2:
        st.info("Dados insuficientes para análise. Aguarde pelo menos 2 pontos de equity.")
        return

    equity_df = equity_df.sort_values("date")
    equity_df["ret"] = equity_df["equity"].pct_change()
    equity_df["drawdown"] = equity_df["equity"] / equity_df["equity"].cummax() - 1

    # Métricas
    first = equity_df.iloc[0]["equity"]
    last = equity_df.iloc[-1]["equity"]
    total_ret = (last / first - 1) * 100

    days = (equity_df.iloc[-1]["date"] - equity_df.iloc[0]["date"]).days
    years = max(days / 365.25, 0.01)
    cagr = ((last / first) ** (1 / years) - 1) * 100 if days >= 30 else None

    ret_series = equity_df["ret"].dropna()
    vol = ret_series.std() * (252 ** 0.5) * 100
    sharpe = (ret_series.mean() * 252) / (ret_series.std() * (252 ** 0.5)) if ret_series.std() > 0 else 0
    max_dd = equity_df["drawdown"].min() * 100

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card("Retorno Total", format_pct(total_ret), delta=None, delta_positive=total_ret >= 0)
    with col2:
        render_metric_card("CAGR", format_pct(cagr) if cagr is not None else "—")
    with col3:
        render_metric_card("Sharpe", f"{sharpe:.2f}")
    with col4:
        render_metric_card("Max Drawdown", f"{max_dd:.2f}%", delta_positive=False)

    st.markdown("---")

    # Gráfico de equity
    st.markdown('<div class="section-title">Curva de Patrimônio</div>', unsafe_allow_html=True)

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=equity_df["date"],
        y=equity_df["equity"],
        mode="lines",
        name="Patrimônio",
        line=dict(color="#3b82f6", width=2),
        fill="tozeroy",
        fillcolor="rgba(59, 130, 246, 0.08)",
    ))
    fig.add_hline(y=CAPITAL, line_dash="dash", line_color="#374151")
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#9ca3af", size=11),
        xaxis=dict(gridcolor="#1e293b"),
        yaxis=dict(gridcolor="#1e293b", tickprefix="R$ ", tickformat=",.0f"),
        margin=dict(l=0, r=0, t=10, b=0),
        height=250,
    )
    st.plotly_chart(fig, use_container_width=True)

    benchmark = load_ticker_prices("BOVA11.SA")
    if not benchmark.empty:
        benchmark = benchmark[["date", "c"]].dropna().sort_values("date")
        comparison = pd.merge_asof(
            equity_df[["date", "equity"]].sort_values("date"),
            benchmark.rename(columns={"c": "benchmark"}),
            on="date",
            direction="backward",
        ).dropna()
        if len(comparison) >= 2:
            comparison["QuantB3 (%)"] = (comparison["equity"] / comparison["equity"].iloc[0] - 1) * 100
            comparison["BOVA11 (%)"] = (comparison["benchmark"] / comparison["benchmark"].iloc[0] - 1) * 100
            st.markdown('<div class="section-title">Comparativo com BOVA11</div>', unsafe_allow_html=True)
            fig_benchmark = go.Figure()
            fig_benchmark.add_trace(go.Scatter(
                x=comparison["date"], y=comparison["QuantB3 (%)"], name="QuantB3",
                line=dict(color="#3b82f6", width=2),
            ))
            fig_benchmark.add_trace(go.Scatter(
                x=comparison["date"], y=comparison["BOVA11 (%)"], name="BOVA11",
                line=dict(color="#f59e0b", width=2),
            ))
            fig_benchmark.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                font=dict(family="Inter", color="#9ca3af", size=11),
                xaxis=dict(gridcolor="#1e293b"), yaxis=dict(gridcolor="#1e293b", ticksuffix="%"),
                margin=dict(l=0, r=0, t=10, b=0), height=250,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            )
            st.plotly_chart(fig_benchmark, use_container_width=True)

    # Gráfico de drawdown
    st.markdown('<div class="section-title">Drawdown</div>', unsafe_allow_html=True)

    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(
        x=equity_df["date"],
        y=equity_df["drawdown"] * 100,
        mode="lines",
        fill="tozeroy",
        fillcolor="rgba(239, 68, 68, 0.15)",
        line=dict(color="#ef4444", width=1.5),
        name="Drawdown",
    ))
    fig2.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#9ca3af", size=11),
        xaxis=dict(gridcolor="#1e293b"),
        yaxis=dict(gridcolor="#1e293b", ticksuffix="%"),
        margin=dict(l=0, r=0, t=10, b=0),
        height=200,
    )
    st.plotly_chart(fig2, use_container_width=True)

    render_period_comparison(equity_df)


PERIODOS_COMPARACAO = {"30 dias": 30, "90 dias": 90, "180 dias": 180, "Desde o início": None}


@st.cache_data(ttl=300)
def load_orders_between(start: date, end: date) -> list:
    """Carrega ordens com data de execução no período (todos os status)."""
    try:
        from src.db.repositories import get_orders
        return get_orders(start_date=start, end_date=end)
    except Exception as e:
        st.warning(f"Erro ao carregar ordens do período: {e}")
        return []


def _pct_or_dash(value, signed: bool = True) -> str:
    if value is None or pd.isna(value):
        return "—"
    return format_pct(value * 100) if signed else f"{value * 100:.1f}%"


def render_period_comparison(equity_df: pd.DataFrame) -> None:
    """Patrimônio vs BOVA11 e CDI, drawdown, turnover, custos e cancelamentos no mesmo período."""
    from src.reporting.performance import (
        cancel_rate,
        compare_period,
        turnover_and_costs,
        window_from,
    )

    st.markdown('<div class="section-title">Comparativo no Período</div>', unsafe_allow_html=True)
    escolha = st.radio(
        "Período do comparativo",
        list(PERIODOS_COMPARACAO),
        index=1,
        horizontal=True,
        key="periodo_comparativo",
    )

    eq = pd.Series(
        equity_df["equity"].astype(float).values,
        index=pd.to_datetime(equity_df["date"]).values,
    ).sort_index()
    fim = eq.index[-1]
    dias = PERIODOS_COMPARACAO[escolha]
    inicio = eq.index[0] if dias is None else fim - pd.Timedelta(days=dias)

    bova_df = load_ticker_prices("BOVA11.SA")
    if bova_df.empty:
        bova = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    else:
        bova = pd.Series(
            bova_df["c"].astype(float).values,
            index=pd.to_datetime(bova_df["date"]).values,
        ).sort_index()

    res = compare_period(window_from(eq, inicio), window_from(bova, inicio) if not bova.empty else bova)
    if res.get("erro"):
        st.info(res["erro"])
        return

    orders = pd.DataFrame(load_orders_between(inicio.date(), fim.date()))
    if not orders.empty:
        orders["exec_date"] = pd.to_datetime(orders["exec_date"])
        orders = orders[orders["exec_date"] >= inicio]
    filled = orders[orders["status"] == "FILLED"] if not orders.empty else orders
    custos = turnover_and_costs(filled, eq.loc[res["inicio"]:res["fim"]])
    canc = cancel_rate(orders)

    st.caption(
        f"Período de {res['inicio']:%d/%m/%Y} a {res['fim']:%d/%m/%Y}. "
        "CDI é aproximação fixa de 14,5% a.a., não a série oficial do BCB."
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_metric_card("Patrimônio no período", _pct_or_dash(res["ret_patrimonio"]),
                           None, res["ret_patrimonio"] >= 0)
    with c2:
        render_metric_card("BOVA11 no período", _pct_or_dash(res["ret_bova11"]),
                           None, res["ret_bova11"] >= 0)
    with c3:
        render_metric_card("CDI aproximado", _pct_or_dash(res["ret_cdi"]))
    with c4:
        render_metric_card("Diferença vs BOVA11", _pct_or_dash(res["vs_bova11"]).replace(
            "%", " p.p."), None, res["vs_bova11"] >= 0)

    d1, d2, d3, d4, d5 = st.columns(5)
    with d1:
        render_metric_card("Drawdown máx. patrimônio", _pct_or_dash(res["mdd_patrimonio"], signed=False))
    with d2:
        render_metric_card("Drawdown máx. BOVA11", _pct_or_dash(res["mdd_bova11"], signed=False))
    with d3:
        render_metric_card("Turnover", _pct_or_dash(custos["turnover"], signed=False))
    with d4:
        render_metric_card("Custos no período", format_currency(custos["custos"]),
                           _pct_or_dash(custos["custos_pct_patrimonio"], signed=False) + " do patrimônio")
    with d5:
        render_metric_card("Ordens canceladas", _pct_or_dash(canc["taxa"], signed=False),
                           f"{canc['canceladas']} de {canc['executadas'] + canc['canceladas']}")

    curvas = res["curvas"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=curvas.index, y=curvas["patrimonio"], mode="lines",
                             name="QuantB3", line=dict(color="#3b82f6", width=2)))
    fig.add_trace(go.Scatter(x=curvas.index, y=curvas["bova11"], mode="lines",
                             name="BOVA11", line=dict(color="#f59e0b", width=1.5)))
    fig.add_trace(go.Scatter(x=curvas.index, y=curvas["cdi"], mode="lines",
                             name="CDI aprox.", line=dict(color="#6b7280", width=1, dash="dot")))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#9ca3af", size=11),
        xaxis=dict(gridcolor="#1e293b"),
        yaxis=dict(gridcolor="#1e293b", title="Base 100"),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
        margin=dict(l=0, r=0, t=10, b=0),
        height=260,
    )
    st.plotly_chart(fig, use_container_width=True)


def page_runs():
    """Página de histórico de jobs."""
    st.markdown('<div class="section-title">Histórico de Execuções (Jobs)</div>', unsafe_allow_html=True)

    runs = load_recent_runs(limit=30)

    if not runs:
        st.info("Nenhuma execução registrada.")
        return

    rows = []
    for r in runs:
        started = r.get("started_at", "")
        finished = r.get("finished_at", "")
        duration = ""
        if started and finished:
            try:
                d = (pd.Timestamp(finished) - pd.Timestamp(started)).total_seconds()
                duration = f"{d:.0f}s"
            except Exception:
                pass

        rows.append({
            "Job": r.get("job", ""),
            "Início": started,
            "Fim": finished,
            "Duração": duration,
            "Status": r.get("status", ""),
            "Log": (r.get("log", "") or "")[:100],
        })

    df = pd.DataFrame(rows)

    def color_status(val):
        colors = {
            "success": "color: #10b981",
            "error": "color: #ef4444",
            "running": "color: #f59e0b",
        }
        return colors.get(val, "")

    styled = df.style.map(color_status, subset=["Status"])
    st.dataframe(styled, use_container_width=True, hide_index=True)


# =============================================================================
# NAVEGAÇÃO E LAYOUT PRINCIPAL
# =============================================================================

def page_journal():
    """Permite registrar o contexto humano das decisões da simulação."""
    st.markdown('<div class="section-title">Diário da Carteira</div>', unsafe_allow_html=True)
    st.caption("Registre aportes, decisões, observações de mercado e ajustes. O diário não altera a simulação.")

    try:
        from src.db.repositories import add_journal_entry, get_journal_entries
        with st.form("journal_entry", clear_on_submit=True):
            col_date, col_ticker, col_category = st.columns([1, 1, 1])
            with col_date:
                entry_date = st.date_input("Data", value=date.today())
            with col_ticker:
                ticker = st.text_input("Ticker (opcional)", placeholder="Ex.: VALE3.SA")
            with col_category:
                category = st.selectbox("Categoria", ["Decisão", "Aporte", "Mercado", "Ajuste", "Observação"])
            note = st.text_area("Anotação", placeholder="Contexto, hipótese ou decisão tomada...")
            submitted = st.form_submit_button("Salvar anotação", use_container_width=True)
            if submitted:
                if not note.strip():
                    st.error("Escreva uma anotação antes de salvar.")
                else:
                    add_journal_entry(entry_date, ticker, category, note)
                    st.cache_data.clear()
                    st.success("Anotação salva no diário.")

        entries = get_journal_entries()
        if entries:
            df = pd.DataFrame([
                {
                    "Data": _format_date(entry.get("entry_date")),
                    "Categoria": entry.get("category", ""),
                    "Ticker": entry.get("ticker") or "—",
                    "Anotação": entry.get("note", ""),
                }
                for entry in entries
            ])
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhuma anotação registrada ainda.")
    except Exception as exc:
        st.warning("O diário precisa da migração de banco antes do primeiro uso.")
        with st.expander("Detalhes técnicos"):
            st.code("sql/011_dashboard_journal.sql", language="text")
            st.caption(str(exc))


def page_market_events():
    """Entrada estruturada de alertas do IBRX Model Watch.

    O dashboard aceita o registro, mas não confirma fatos automaticamente e
    não transforma notícias em ordens. A confirmação requer uma fonte externa
    revisada antes de o evento ser elegível como feature.
    """
    st.markdown('<div class="section-title">IBRX Model Watch</div>', unsafe_allow_html=True)
    st.caption(
        "Cadastre alertas estruturados para validação. Somente eventos confirmados, "
        "já divulgados e com a feature habilitada podem chegar ao treinamento."
    )

    try:
        from src.db.repositories import add_market_event, get_market_events
        try:
            from src.db.repositories import upsert_market_event_staging
        except ImportError as exc:
            # O hot reload do Streamlit pode manter um módulo auxiliar antigo
            # em memória enquanto esta página já foi atualizada. Recarrega-o
            # uma vez antes de concluir que o deploy ainda não terminou.
            import importlib
            import src.db.repositories as repositories
            repositories = importlib.reload(repositories)
            upsert_market_event_staging = getattr(
                repositories, "upsert_market_event_staging", None
            )
            if upsert_market_event_staging is None:
                st.info("Atualização do aplicativo em andamento. Recarregue a página em alguns instantes.")
                with st.expander("Detalhe técnico"):
                    st.caption(str(exc))
                return
        from src.events.staging import read_watch_staging_bytes

        with st.expander("Importar CSV do IBRX Model Watch para auditoria"):
            st.caption("A carga vai apenas para market_event_staging; não habilita features, sinais ou ordens.")
            uploaded = st.file_uploader("CSV UTF-8", type=["csv"], key="watch_csv_upload")
            if uploaded is not None:
                try:
                    staging_records = read_watch_staging_bytes(uploaded.getvalue())
                    preview = pd.DataFrame(staging_records)
                    st.success(f"Arquivo válido: {len(staging_records)} eventos bloqueados para validação.")
                    st.dataframe(
                        preview[["event_id", "event_type", "ticker", "validation_status", "oos_enabled", "confirmed"]],
                        use_container_width=True,
                        hide_index=True,
                    )
                    if st.button("Importar somente para auditoria", key="import_watch_staging", use_container_width=True):
                        count = upsert_market_event_staging(staging_records)
                        st.success(f"{count} registros importados para staging. Nenhum foi promovido ao modelo.")
                except UnicodeDecodeError:
                    st.error("O arquivo deve estar em UTF-8 ou UTF-8 com BOM.")
                except Exception as exc:
                    st.error(f"CSV inválido ou não importável: {exc}")

        with st.form("market_event", clear_on_submit=True):
            left, right = st.columns(2)
            with left:
                event_class = st.selectbox("Classe", ["POINT", "REGIME"], format_func=lambda x: "Pontual" if x == "POINT" else "Regime persistente")
                event_type = st.selectbox(
                    "Tipo do evento",
                    [
                        "CORPORATE_ACTION",
                        "IBRX_COMPOSITION",
                        "B3_REGULATORY",
                        "HIGH_VOLATILITY_REGIME",
                        "RISK_OFF_REGIME",
                    ],
                )
                ticker = st.text_input("Ticker (vazio = mercado inteiro)", placeholder="Ex.: VALE3.SA")
                published_at = st.date_input("Data de divulgação", value=date.today())
            with right:
                effective_date = st.date_input("Data efetiva", value=date.today())
                valid_from = st.date_input("Início da vigência", value=date.today())
                valid_to = st.date_input("Fim da vigência (regime)", value=None)
                source_name = st.text_input("Fonte confiável", placeholder="Ex.: B3, CVM, RI da companhia")
            source_url = st.text_input("URL da fonte", placeholder="https://...")
            source_reference = st.text_input("Referência da fonte (opcional)", placeholder="Comunicado, ofício, fato relevante...")
            summary = st.text_area("Resumo factual", placeholder="Descreva o fato verificável, sem recomendação de ordem.")
            submitted = st.form_submit_button("Registrar para validação", use_container_width=True)

            if submitted:
                if not source_name.strip() or not (source_url.strip() or source_reference.strip()):
                    st.error("Informe a fonte e ao menos uma URL ou referência verificável.")
                elif not summary.strip():
                    st.error("Inclua um resumo factual para a etapa de validação.")
                else:
                    event_id = add_market_event(
                        ticker=ticker,
                        event_type=event_type,
                        event_class=event_class,
                        published_at=published_at,
                        effective_date=effective_date,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        source_name=source_name,
                        source_url=source_url,
                        source_reference=source_reference,
                        summary=summary,
                    )
                    st.cache_data.clear()
                    st.success(f"Alerta #{event_id} registrado como PENDING_VALIDATION.")

        events = get_market_events()
        if events:
            event_df = pd.DataFrame(events)
            columns = [
                "id", "ticker", "event_type", "event_class", "published_at",
                "effective_date", "valid_from", "valid_to", "source_name", "status",
                "confirmed", "summary",
            ]
            available = [column for column in columns if column in event_df.columns]
            st.dataframe(event_df[available], use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum alerta cadastrado. Registros pendentes não são usados pelo modelo.")
    except Exception as exc:
        st.warning("A tela de eventos precisa da migração de banco antes do primeiro uso.")
        with st.expander("Detalhes técnicos"):
            st.code("sql/012_market_events.sql", language="text")
            st.caption(str(exc))


def page_settings():
    """Gerencia destinatários de e-mail sem expor credenciais do provedor."""
    from src.db.repositories import get_email_recipients, set_email_recipient_active, upsert_email_recipient

    st.markdown('<div class="section-title">Notificações por e-mail</div>', unsafe_allow_html=True)
    st.caption("Os destinatários salvos aqui serão usados pelos jobs do GitHub Actions.")

    with st.form("add_email_recipient", clear_on_submit=True):
        email = st.text_input("E-mail do destinatário", placeholder="nome@empresa.com")
        label = st.text_input("Nome ou rótulo (opcional)", placeholder="Ex.: Operações")
        submitted = st.form_submit_button("Adicionar destinatário", use_container_width=True)
        if submitted:
            if not email or "@" not in email:
                st.error("Informe um endereço de e-mail válido.")
            else:
                try:
                    upsert_email_recipient(email, label)
                    st.success("Destinatário salvo.")
                except Exception as e:
                    st.error(f"Não foi possível salvar o destinatário: {e}")

    try:
        recipients = get_email_recipients()
    except Exception as e:
        st.error(f"Não foi possível carregar os destinatários: {e}")
        return

    if not recipients:
        st.info("Nenhum destinatário configurado.")
        return

    for recipient in recipients:
        cols = st.columns([4, 2, 1])
        cols[0].write(recipient["email"])
        cols[1].caption(recipient.get("label") or "Sem rótulo")
        is_active = bool(recipient["active"])
        action = "Desativar" if is_active else "Ativar"
        if cols[2].button(action, key=f"recipient_{recipient['id']}"):
            try:
                set_email_recipient_active(recipient["id"], not is_active)
                st.rerun()
            except Exception as e:
                st.error(f"Não foi possível atualizar o destinatário: {e}")


def _next_weekday(d: date, weekday: int) -> date:
    days_ahead = weekday - d.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return d + timedelta(days=days_ahead)


def main():
    """Ponto de entrada principal do dashboard."""

    # Verifica autenticação
    if not check_authentication():
        return

    # Sidebar
    with st.sidebar:
        st.markdown("""
        <div style='padding: 1rem 0;'>
            <div style='font-family: JetBrains Mono, monospace; font-size: 1.3rem;
                        font-weight: 600; color: #e2e8f0;'>
                QUANT<span style='color: #3b82f6;'>B3</span>
            </div>
            <div style='font-family: Inter, sans-serif; font-size: 0.7rem;
                        color: #4b5563; margin-top: 0.2rem; letter-spacing: 0.1em;
                        text-transform: uppercase;'>
                Cockpit Quantitativo v1.0
            </div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("---")

        page = st.radio(
            "Navegação",
            options=["Resumo", "Operação", "Carteira", "Sinais", "Ordens", "Histórico por Ativo", "Performance", "Diário", "Eventos", "Jobs", "Configurações"],
            label_visibility="collapsed",
        )

        st.markdown("---")

        # Info do modelo
        st.markdown("""
        <div style='font-family: Inter, sans-serif; font-size: 0.72rem; color: #4b5563;'>
            <div style='color: #6b7280; font-weight: 600; margin-bottom: 0.5rem;
                        text-transform: uppercase; letter-spacing: 0.08em;'>
                Modelo Ativo
            </div>
            <div>LightGBM_Fwd10</div>
            <div>Sticky + LiqP10</div>
            <div style='margin-top: 0.5rem;'>Capital: R$ 2.000</div>
            <div>Posições: 8</div>
            <div>Stop: -5%</div>
            <div>Take: 1:2,5</div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("---")

        # Botão de atualizar
        if st.button("Atualizar dados", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        # Logout
        if st.button("Sair", use_container_width=True):
            st.session_state.authenticated = False
            st.session_state.pop("authenticated_user", None)
            st.session_state.pop("authentication_method", None)
            st.rerun()

    # Conteúdo principal
    if page == "Resumo":
        st.title("Resumo Geral")
        page_home()
    elif page == "Operação":
        st.title("Operação")
        page_operation()
    elif page == "Carteira":
        st.title("Carteira Atual")
        page_portfolio()
    elif page == "Sinais":
        st.title("Sinais Semanais")
        page_signals()
    elif page == "Ordens":
        st.title("Histórico de Ordens")
        page_orders()
    elif page == "Histórico por Ativo":
        st.title("Histórico por Ativo")
        page_asset_history()
    elif page == "Performance":
        st.title("Análise de Performance")
        page_equity()
    elif page == "Diário":
        st.title("Diário da Carteira")
        page_journal()
    elif page == "Eventos":
        st.title("IBRX Model Watch")
        page_market_events()
    elif page == "Jobs":
        st.title("Histórico de Jobs")
        page_runs()
    elif page == "Configurações":
        st.title("Configurações")
        page_settings()


if __name__ == "__main__":
    main()
