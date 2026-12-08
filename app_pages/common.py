from __future__ import annotations

import pandas as pd
import streamlit as st
import db

MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def brl(value: float) -> str:
    return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def selected_year() -> int:
    df = db.get_transactions()
    years = sorted(set(df["date"].dt.year.dropna().astype(int))) if not df.empty else []
    years = sorted(set(years) | set(db.get_product_years()))
    if 2026 not in years:
        years.append(2026)
    return int(st.sidebar.selectbox("Ano", sorted(years, reverse=True)))


def month_range_filter(df: pd.DataFrame, key: str) -> pd.DataFrame:
    options = ["Todos os meses", *MONTHS]
    selected = st.sidebar.selectbox(
        "Mês", options, index=0, key=f"{key}_month_selector",
    )
    chosen = list(range(1, 13)) if selected == "Todos os meses" else [MONTHS.index(selected) + 1]
    st.session_state[f"{key}_selected_months"] = chosen
    return df[df["month"].isin(chosen)].copy()


def export_csv(df: pd.DataFrame, label: str, filename: str):
    data = df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    st.download_button(label, data, filename, "text/csv", use_container_width=True)


def warning_reconciliation(year: int, transactions: pd.DataFrame):
    """Compare itemized receipts and expenses with the consolidated monthly totals."""
    summary = db.get_monthly_summary(year).set_index("month")
    detail_totals: dict[tuple[str, int], float] = {}
    if not transactions.empty:
        details = transactions.copy()
        details["month"] = details.date.dt.month
        grouped = details.groupby(["kind", "month"])["amount"].sum()
        detail_totals = {(str(kind), int(month)): float(value) for (kind, month), value in grouped.items()}

    differences = []
    for kind, summary_column, label in (
        ("Receita", "revenue", "Receitas"),
        ("Despesa", "expenses", "Despesas"),
    ):
        for month in range(1, 13):
            detail_total = detail_totals.get((kind, month), 0.0)
            consolidated = float(summary.loc[month, summary_column])
            delta = detail_total - consolidated
            if abs(delta) > 0.02:
                differences.append(f"{label} {MONTHS[month - 1]}: {brl(delta)}")

    if differences:
        st.warning(
            "Conciliação pendente (lançamentos detalhados menos resumo consolidado): "
            + "; ".join(differences[:8])
            + (f"; e mais {len(differences) - 8} diferenças" if len(differences) > 8 else "")
            + ". Os gráficos de totais usam o resumo consolidado; os gráficos por categoria e forma de pagamento usam os lançamentos."
        )

def period_transactions(year: int) -> pd.DataFrame:
    df = db.get_transactions()
    if df.empty:
        return df
    return df[df.date.dt.year == year].copy()
