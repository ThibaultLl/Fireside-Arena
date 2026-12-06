"""Mise en forme des détails consultables au survol."""

from html import escape


def detail_tooltip(title: str, stats: str, description: str = "") -> str:
    name = escape(title)
    summary = escape(stats)
    rules = escape(description).replace("\n", "<br>")
    content = f'<p style="font-size:14pt; margin-top:10px;">{rules}</p>' if rules else ""
    return (
        '<table width="345" cellpadding="8"><tr><td>'
        f'<span style="font-size:17pt; font-weight:bold; color:#ffe0a2;">{name}</span>'
        f'<br><span style="font-size:11pt; color:#bcd8e4;">{summary}</span>'
        f"{content}</td></tr></table>"
    )
