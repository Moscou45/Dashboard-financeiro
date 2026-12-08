import pandas as pd
import streamlit as st

import db
from app_pages.common import MONTHS, brl, selected_year, month_range_filter, period_transactions, export_csv


PAYMENT_ORDER = [
    "Cartão de crédito", "Cartão de débito", "Dinheiro", "Pix", "Transferência",
]
FIXED_CATEGORIES = [
    "COLABORADOR", "ENERGIA", "INTERNET", "PRO-LABORE", "PROGRAMA NEX",
]
VARIABLE_CATEGORIES = [
    "BOLETOS", "COMPRA A VISTA", "FRETE", "IMPOSTO", "LOJA", "OUTROS", "SACOLA",
]



def _render_frame(frame: pd.DataFrame, money_columns: list[str] | None = None):
    """Render a compact, theme-aware table with a real HTML header."""
    if frame.empty:
        st.dataframe(frame, hide_index=True, width="stretch")
        return
    shown = frame.copy()
    money_columns = money_columns or [column for column in shown.columns if column != "Data"]
    formatters = {}
    for column in shown.columns:
        if column == "Data":
            shown[column] = pd.to_datetime(shown[column], errors="coerce").dt.strftime("%d/%m/%Y")
            shown[column] = shown[column].fillna("")
        elif column in money_columns:
            formatters[column] = lambda value: brl(float(value)) if pd.notna(value) else "R$ 0,00"
    dark = st.session_state.get("app_dark_mode", False)
    bg = "#121d30" if dark else "#ffffff"
    head = "#1b2940" if dark else "#f4f7fb"
    color = "#e5eaf2" if dark else "#263449"
    border = "#29384f" if dark else "#e5eaf2"
    html = shown.to_html(index=False, escape=True, border=0, formatters=formatters, classes="dfc-table")
    st.markdown(
        f'<div style="overflow-x:auto;border:1px solid {border};border-radius:10px;max-height:520px;overflow-y:auto">'
        f'<style>.dfc-table{{border-collapse:collapse;width:100%;font-family:Inter,Arial,sans-serif;color:{color};background:{bg}}}'
        f'.dfc-table th{{position:sticky;top:0;background:{head};color:{color};font-weight:600;text-align:left;z-index:1}}'
        f'.dfc-table th,.dfc-table td{{padding:10px 12px;border-bottom:1px solid {border};white-space:nowrap}}'
        f'.dfc-table td:nth-child(n+3){{text-align:right}}.dfc-table tr:hover td{{background:{head}}}</style>{html}</div>',
        unsafe_allow_html=True,
    )

def _money_columns(frame: pd.DataFrame) -> dict:
    return {
        column: st.column_config.NumberColumn(format="R$ %.2f")
        for column in frame.columns
        if column != "Data"
    }


def _expense_section(label: str, expense_type: str, rows: pd.DataFrame, selected_months: list[int], categories: list[str], can_edit: bool):
    st.subheader(label)
    if can_edit:
        with st.form(f"add_{expense_type.casefold()}_expense", clear_on_submit=True):
            a, b = st.columns(2)
            when = a.date_input("Data", value=pd.Timestamp.today().date(), key=f"{expense_type}_date")
            category = b.selectbox("Categoria", categories, index=None, key=f"{expense_type}_category")
            amount = a.number_input("Valor (R$)", min_value=0.01, step=10.0, format="%.2f", key=f"{expense_type}_amount")
            description = b.text_input("Descrição", placeholder="Ex.: fornecedor, detalhe do gasto", key=f"{expense_type}_description")
            submitted = st.form_submit_button(f"Adicionar despesa {expense_type.casefold()}", type="primary", width="stretch")
        if submitted:
            if not category or not category.strip():
                st.error("Informe a categoria da despesa.")
            else:
                db.add_transaction(
                    when, "Despesa", category, amount,
                    expense_type=expense_type, description=description,
                )
                st.success(f"Despesa {expense_type.casefold()} salva no Lançamento.")
                st.rerun()
    else:
        st.caption("Somente o proprietário pode cadastrar despesas.")

    visible = rows[rows["date"].dt.month.isin(selected_months)].copy() if not rows.empty else rows.copy()
    if visible.empty:
        st.caption("Nenhuma despesa deste tipo no período selecionado.")
        return
    visible = visible.rename(columns={
        "date": "Data", "category": "Categoria", "amount": "Valor",
        "description": "Descrição",
    })
    visible["Descrição"] = visible["Descrição"].fillna("")
    visible = visible[["Data", "Categoria", "Valor", "Descrição"]].sort_values("Data", ascending=False)
    _render_frame(visible, ["Valor"])
    export_csv(visible, f"Exportar {label} CSV", f"dfc_{expense_type.casefold()}.csv")


def render():
    st.title("Lançamento")
    can_edit = st.session_state.get("app_role") == "owner"
    if not can_edit:
        st.info("Acesso somente para consulta. Apenas o proprietário pode cadastrar movimentações.")
    year = selected_year()
    transactions = period_transactions(year)
    data = transactions.copy()
    if not data.empty:
        data["day"] = data["date"].dt.normalize()
        all_days = pd.DatetimeIndex(sorted(data["day"].dropna().unique()), name="Data")
    else:
        all_days = pd.DatetimeIndex([], name="Data")

    daily = pd.DataFrame(index=all_days)
    revenue = data[data["kind"] == "Receita"].copy() if not data.empty else pd.DataFrame()
    if not revenue.empty:
        revenue["payment_method"] = revenue["payment_method"].fillna("Não informada").replace("", "Não informada")
        pivot = revenue.pivot_table(
            index="day", columns="payment_method", values="amount",
            aggfunc="sum", fill_value=0,
        ).reindex(all_days, fill_value=0)
    else:
        pivot = pd.DataFrame(index=all_days)

    for method in PAYMENT_ORDER:
        daily[method] = (
            pd.to_numeric(pivot[method], errors="coerce").fillna(0.0)
            if method in pivot.columns else 0.0
        )
    # Preserve the total of older receipts even when their method is no longer offered.
    daily["Entradas"] = pivot.sum(axis=1).reindex(all_days, fill_value=0.0)
    daily.index.name = "Data"
    daily = daily.reset_index()
    daily["month"] = daily["Data"].dt.month if not daily.empty else pd.Series(dtype="int64")

    filtered_daily = month_range_filter(daily, "dfc_months")
    if not filtered_daily.empty:
        filtered_daily = filtered_daily[filtered_daily["Data"].dt.dayofweek != 6]
    selected_months = st.session_state.get("dfc_months_selected_months", list(range(1, 13)))

    expense_rows = data[data["kind"] == "Despesa"].copy() if not data.empty else pd.DataFrame(
        columns=["date", "category", "amount", "expense_type", "description"]
    )
    expense_rows["expense_type"] = expense_rows["expense_type"].fillna("").replace("", "Sem classificação")
    fixed = expense_rows[expense_rows["expense_type"].astype(str).str.casefold().str.startswith("fix")].copy()
    variable = expense_rows[expense_rows["expense_type"].astype(str).str.casefold().str.startswith("vari")].copy()
    other = expense_rows[~expense_rows.index.isin(fixed.index) & ~expense_rows.index.isin(variable.index)].copy()

    filtered_expenses = expense_rows[expense_rows["date"].dt.month.isin(selected_months)] if not expense_rows.empty else expense_rows
    in_total = float(filtered_daily["Entradas"].sum()) if not filtered_daily.empty else 0.0
    out_total = float(filtered_expenses["amount"].sum()) if not filtered_expenses.empty else 0.0

    receipts = filtered_daily[["Data", *PAYMENT_ORDER, "Entradas"]].copy()
    receipts = receipts[receipts["Entradas"] != 0]
    if receipts.empty:
        receipts = pd.DataFrame(columns=["Data", *PAYMENT_ORDER, "Entradas"])

    with st.container(border=True):
        st.subheader("Receitas")
        if can_edit:
            with st.form("add_revenue", clear_on_submit=True):
                a, b = st.columns(2)
                when = a.date_input("Data", value=pd.Timestamp.today().date(), key="revenue_date")
                category = b.text_input("Categoria", placeholder="Ex.: vendas, serviços", key="revenue_category")
                amount = a.number_input("Valor (R$)", min_value=0.01, step=10.0, format="%.2f", key="revenue_amount")
                method = b.selectbox("Forma de pagamento", PAYMENT_ORDER, key="revenue_payment_method")
                submitted = st.form_submit_button("Adicionar receita", type="primary", width="stretch")
            if submitted:
                if not category or not category.strip():
                    st.error("Informe uma categoria para a receita.")
                else:
                    db.add_transaction(when, "Receita", category, amount, method)
                    st.success("Receita salva no Lançamento.")
                    st.rerun()
        else:
            st.caption("Somente o proprietário pode cadastrar receitas.")

        _render_frame(receipts, PAYMENT_ORDER + ["Entradas"])
        if receipts.empty:
            st.caption("Nenhuma receita no período selecionado. Use o formulário acima para lançar uma receita.")
        export_csv(receipts, "Exportar receitas CSV", f"dfc_receitas_{year}.csv")

    if not other.empty:
        with st.expander("Despesas antigas sem classificação fixa ou variável"):
            visible = other[other["date"].dt.month.isin(selected_months)].copy()
            if not visible.empty:
                visible = visible.rename(columns={"date": "Data", "category": "Categoria", "amount": "Valor", "description": "Descrição"})
                visible["Descrição"] = visible["Descrição"].fillna("")
                visible = visible[["Data", "Categoria", "Valor", "Descrição"]].sort_values("Data", ascending=False)
                _render_frame(visible, ["Valor"])
            else:
                st.caption("Nenhuma despesa sem classificação neste período.")

    _expense_section("Despesas fixas", "Fixa", fixed, selected_months, FIXED_CATEGORIES, can_edit)
    _expense_section("Despesas variáveis", "Variável", variable, selected_months, VARIABLE_CATEGORIES, can_edit)

    daily_summary = pd.DataFrame(index=all_days)
    daily_summary["Entradas"] = daily["Entradas"].to_numpy() if not daily.empty else []
    daily_summary["Saídas"] = 0.0
    if not expense_rows.empty:
        expense_by_day = expense_rows.assign(day=expense_rows["date"].dt.normalize()).groupby("day")["amount"].sum()
        daily_summary["Saídas"] = expense_by_day.reindex(all_days, fill_value=0.0)
    daily_summary["Saldo do dia"] = daily_summary["Entradas"] - daily_summary["Saídas"]
    daily_summary.index.name = "Data"
    daily_summary = daily_summary.reset_index()
    daily_summary["month"] = daily_summary["Data"].dt.month
    selected_daily = daily_summary[
        daily_summary["month"].isin(selected_months)
        & (daily_summary["Data"].dt.dayofweek != 6)
    ]
    if not selected_daily.empty:
        with st.expander("Resumo diário de entradas, saídas e saldo"):
            visible = selected_daily.drop(columns=["month"])
            _render_frame(visible, [column for column in visible.columns if column != "Data"])
            export_csv(visible, "Exportar resumo diário CSV", f"dfc_resumo_diario_{year}.csv")


    _transaction_editor(transactions, can_edit, year)


def _transaction_editor(transactions: pd.DataFrame, can_edit: bool, year: int):
    if not can_edit or transactions.empty:
        return
    st.divider()
    with st.expander("Corrigir ou excluir lançamento"):
        options = transactions.sort_values(["date", "id"], ascending=[False, False]).copy()
        labels = {
            int(row.id): (
                f"{row.date:%d/%m/%Y} · {row.kind} · {row.category} · "
                f"{brl(float(row.amount))} · {row.description or 'sem descrição'}"
            )
            for row in options.itertuples()
        }
        selected_id = st.selectbox(
            "Lançamento", list(labels), format_func=lambda item: labels[item],
            key=f"transaction_edit_select_{year}",
        )
        current = options.loc[options["id"].astype(int) == int(selected_id)].iloc[0]
        with st.form(f"transaction_edit_form_{selected_id}"):
            a, b = st.columns(2)
            when = a.date_input("Data", value=current["date"].date(), key=f"edit_date_{selected_id}")
            kind = b.selectbox(
                "Tipo", ["Receita", "Despesa"],
                index=0 if current["kind"] == "Receita" else 1,
                key=f"edit_kind_{selected_id}",
            )
            category = a.text_input(
                "Categoria", value=str(current["category"] or ""),
                key=f"edit_category_{selected_id}",
            )
            amount = b.number_input(
                "Valor (R$)", value=float(current["amount"]), step=10.0, format="%.2f",
                key=f"edit_amount_{selected_id}",
            )
            payment_method = None
            expense_type = None
            if kind == "Receita":
                methods = PAYMENT_ORDER
                stored_method = str(current["payment_method"] or "")
                method_options = methods + (["Outro (histórico)"] if stored_method and stored_method not in methods else [])
                default_method = stored_method if stored_method in method_options else methods[0]
                payment_method = st.selectbox(
                    "Forma de pagamento", method_options, index=method_options.index(default_method),
                    key=f"edit_payment_{selected_id}",
                )
                if payment_method == "Outro (histórico)":
                    payment_method = stored_method
            else:
                a, b = st.columns(2)
                stored_type = str(current["expense_type"] or "")
                expense_options = ["Fixa", "Variável", "Sem classificação"]
                default_type = stored_type if stored_type in expense_options else "Sem classificação"
                expense_type = a.selectbox(
                    "Classificação", expense_options, index=expense_options.index(default_type),
                    key=f"edit_expense_type_{selected_id}",
                )
                if expense_type == "Sem classificação":
                    expense_type = None
            description = st.text_input(
                "Descrição", value=str(current["description"] or ""),
                key=f"edit_description_{selected_id}",
            )
            saved = st.form_submit_button("Salvar correção", type="primary", width="stretch")
        if saved:
            if not category.strip():
                st.error("Informe uma categoria.")
            elif amount == 0:
                st.error("O valor não pode ser zero.")
            else:
                try:
                    db.update_transaction(
                        int(selected_id), when, kind, category, amount,
                        payment_method=payment_method, expense_type=expense_type,
                        description=description,
                    )
                except Exception:
                    st.error("Não foi possível salvar a correção. Confira se o lançamento ainda existe e tente novamente.")
                else:
                    st.success("Lançamento atualizado e alteração registrada.")
                    st.rerun()

        confirm_delete = st.checkbox(
            "Confirmo que quero excluir este lançamento",
            key=f"confirm_delete_{selected_id}",
        )
        if st.button("Excluir lançamento", type="secondary", disabled=not confirm_delete, key=f"delete_transaction_{selected_id}"):
            try:
                db.delete_transaction(int(selected_id))
            except Exception:
                st.error("Não foi possível excluir o lançamento. Confira se ele ainda existe e tente novamente.")
            else:
                st.success("Lançamento excluído e ação registrada.")
                st.rerun()

        audit = db.get_transaction_audit(int(selected_id))
        if not audit.empty:
            st.caption("Histórico de alterações")
            audit_view = audit[["action", "changed_at", "actor"]].rename(
                columns={"action": "Ação", "changed_at": "Data e hora", "actor": "Responsável"}
            )
            st.dataframe(audit_view, hide_index=True, width="stretch")


render()
