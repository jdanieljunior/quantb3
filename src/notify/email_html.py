"""Componentes HTML para os e-mails do QuantB3.

Tudo é CSS inline e tabelas, sem CSS externo, sem flexbox e sem grid, para
funcionar no Yahoo Mail, no Gmail e no celular. Todo dado entra escapado: os
componentes recebem texto puro e o escapam aqui, então o chamador não precisa
lembrar de escapar.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Any, Iterable, Optional, Sequence

FONT = "Arial,Helvetica,sans-serif"
MONO = "Consolas,'Courier New',monospace"

INK = "#1f2933"
MUTED = "#6b7785"
BORDER = "#e1e6ec"
BRAND = "#1f3a5f"

# tom -> (cor do texto, cor de fundo)
TONES: dict[str, tuple[str, str]] = {
    "neutral": (INK, "#f4f6f8"),
    "pos": ("#137333", "#e6f4ea"),
    "neg": ("#b3261e", "#fce8e6"),
    "warn": ("#7a4d00", "#fff4d6"),
    "muted": (MUTED, "#f4f6f8"),
}


def esc(value: Any) -> str:
    """Escapa qualquer valor para uso em texto HTML."""
    return escape("" if value is None else str(value), quote=True)


@dataclass(frozen=True)
class Cell:
    """Célula com tom de cor opcional. O texto é escapado na renderização."""

    text: Any
    tone: Optional[str] = None
    bold: bool = False


def _tone_style(tone: Optional[str]) -> str:
    if tone is None:
        return ""
    fg, bg = TONES[tone]
    return f"color:{fg};background:{bg};"


def badge(text: Any, tone: str = "neutral") -> str:
    fg, bg = TONES[tone]
    return (
        f"<span style=\"display:inline-block;padding:2px 8px;border-radius:10px;"
        f"font-family:{FONT};font-size:11px;font-weight:bold;letter-spacing:0.3px;"
        f"color:{fg};background:{bg};\">{esc(text)}</span>"
    )


def header_bar(product: str, subtitle: str, *, warning: Optional[str] = None) -> str:
    """Barra de topo com a marca, o assunto e, se houver, um aviso em destaque."""
    warning_row = ""
    if warning:
        warning_row = (
            "<tr><td style=\"padding:10px 20px 0 20px;\">"
            + badge(warning, "warn")
            + "</td></tr>"
        )
    return (
        f"<tr><td style=\"padding:14px 20px;background:{BRAND};color:#ffffff;"
        f"font-family:{FONT};border-radius:6px 6px 0 0;\">"
        f"<div style=\"font-size:16px;font-weight:bold;\">{esc(product)}</div>"
        f"<div style=\"font-size:13px;opacity:0.9;padding-top:2px;\">{esc(subtitle)}</div>"
        "</td></tr>" + warning_row
    )


def kpi_row(items: Sequence[tuple[str, Any, str]]) -> str:
    """Faixa de indicadores em destaque. Cada item é (rótulo, valor, tom)."""
    width = f"{100 // max(len(items), 1)}%"
    cells = []
    for label, value, tone in items:
        fg, bg = TONES[tone]
        cells.append(
            f"<td width=\"{width}\" valign=\"top\" style=\"padding:10px 8px;background:{bg};"
            f"border-radius:6px;font-family:{FONT};\">"
            f"<div style=\"font-size:11px;color:{MUTED};text-transform:uppercase;"
            f"letter-spacing:0.4px;\">{esc(label)}</div>"
            f"<div style=\"font-size:17px;font-weight:bold;color:{fg};padding-top:4px;"
            f"white-space:nowrap;\">{esc(value)}</div></td>"
        )
    spacer = "<td width=\"8\" style=\"font-size:0;\">&nbsp;</td>"
    return (
        "<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" "
        "border=\"0\"><tr>" + spacer.join(cells) + "</tr></table>"
    )


def section(title: str, inner: str) -> str:
    return (
        "<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" "
        "border=\"0\" style=\"margin-top:18px;\"><tr>"
        f"<td style=\"padding:0 0 6px 0;border-bottom:2px solid {BRAND};font-family:{FONT};"
        f"font-size:13px;font-weight:bold;color:{BRAND};text-transform:uppercase;"
        f"letter-spacing:0.4px;\">{esc(title)}</td></tr>"
        f"<tr><td style=\"padding:8px 0 0 0;font-family:{FONT};\">{inner}</td></tr></table>"
    )


def _cell_html(cell: Any, align: str, zebra: str, is_total: bool) -> str:
    if isinstance(cell, Cell):
        text, tone, bold = cell.text, cell.tone, cell.bold
    else:
        text, tone, bold = cell, None, False
    weight = "bold" if (bold or is_total) else "normal"
    return (
        f"<td align=\"{align}\" style=\"padding:6px 8px;border-bottom:1px solid {BORDER};"
        f"font-family:{FONT};font-size:13px;font-weight:{weight};white-space:nowrap;"
        f"background:{zebra};{_tone_style(tone)}\">{esc(text)}</td>"
    )


def table(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    aligns: Optional[Sequence[str]] = None,
    total: Optional[Sequence[Any]] = None,
) -> str:
    """Tabela com cabeçalho, listras e alinhamento por coluna.

    As células podem ser texto puro ou Cell(texto, tom). Use `total` para uma
    última linha em negrito, separada por uma borda mais forte.
    """
    aligns = list(aligns or ["left"] * len(headers))
    head = "".join(
        f"<th align=\"{aligns[i]}\" style=\"padding:6px 8px;background:{BRAND};color:#ffffff;"
        f"font-family:{FONT};font-size:12px;font-weight:bold;white-space:nowrap;\">{esc(h)}</th>"
        for i, h in enumerate(headers)
    )
    body_rows = []
    for index, row in enumerate(rows):
        zebra = "#ffffff" if index % 2 == 0 else "#f9fafb"
        cells = "".join(
            _cell_html(cell, aligns[i], zebra, False) for i, cell in enumerate(row)
        )
        body_rows.append(f"<tr>{cells}</tr>")
    if total is not None:
        cells = "".join(_cell_html(cell, aligns[i], "#eef2f6", True) for i, cell in enumerate(total))
        body_rows.append(f"<tr>{cells}</tr>")
    return (
        "<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" "
        f"border=\"0\" style=\"border-collapse:collapse;\"><tr>{head}</tr>"
        + "".join(body_rows)
        + "</table>"
    )


def callout(lines: Sequence[Any], tone: str = "warn") -> str:
    """Caixa de aviso com faixa lateral colorida. Cada linha é escapada."""
    fg, bg = TONES[tone]
    body = "<br>".join(esc(line) for line in lines)
    return (
        f"<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" "
        f"border=\"0\"><tr><td style=\"padding:10px 12px;background:{bg};"
        f"border-left:4px solid {fg};border-radius:4px;font-family:{FONT};font-size:13px;"
        f"line-height:1.5;color:{INK};\">{body}</td></tr></table>"
    )


def paragraph(text: Any, *, muted: bool = False) -> str:
    color = MUTED if muted else INK
    size = "12px" if muted else "13px"
    return (
        f"<div style=\"font-family:{FONT};font-size:{size};line-height:1.5;color:{color};"
        f"padding:2px 0;\">{esc(text)}</div>"
    )


def bullets(items: Iterable[Any]) -> str:
    return "".join(paragraph(f"• {item}") for item in items)


def mono_block(text: str) -> str:
    """Bloco monoespaçado, só para texto que não tem tabela própria."""
    return (
        f"<pre style=\"margin:0;padding:12px;background:#f7f9fb;border:1px solid {BORDER};"
        f"border-radius:4px;font-family:{MONO};font-size:12px;line-height:1.45;"
        f"white-space:pre-wrap;word-wrap:break-word;\">{esc(text)}</pre>"
    )


def page(
    *,
    title: str,
    product: str,
    subtitle: str,
    body: str,
    warning: Optional[str] = None,
    footer: str = "Mensagem automática do QuantB3. Não responda a este e-mail.",
) -> str:
    """Documento completo: cabeçalho, título, conteúdo e rodapé, em uma coluna de 680px."""
    return (
        "<!DOCTYPE html>"
        "<html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{esc(title)}</title></head>"
        f"<body style=\"margin:0;padding:16px;background:#f4f5f7;font-family:{FONT};color:{INK};\">"
        "<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\">"
        "<tr><td align=\"center\">"
        "<table role=\"presentation\" width=\"680\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" "
        "style=\"max-width:680px;width:100%;background:#ffffff;border-radius:6px;\">"
        + header_bar(product, subtitle, warning=warning)
        + "<tr><td style=\"padding:14px 20px 0 20px;font-family:"
        + f"{FONT};font-size:15px;font-weight:bold;color:{INK};\">{esc(title)}</td></tr>"
        + f"<tr><td style=\"padding:8px 20px 20px 20px;\">{body}</td></tr>"
        + "<tr><td style=\"padding:12px 20px;font-family:"
        + f"{FONT};font-size:11px;color:{MUTED};border-top:1px solid {BORDER};\">{esc(footer)}</td></tr>"
        "</table></td></tr></table></body></html>"
    )


def spacer(height: int = 12) -> str:
    return f"<div style=\"height:{height}px;line-height:{height}px;font-size:0;\">&nbsp;</div>"
