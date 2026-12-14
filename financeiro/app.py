import hmac
import io
import re
import uuid
from datetime import date, timedelta

import pandas as pd
import streamlit as st
from supabase import create_client

st.set_page_config(
    page_title="Amora Financeiro",
    page_icon="🍰",
    layout="wide",
    initial_sidebar_state="expanded",
)

BUCKET_DEFAULT = "comprovantes"

CATEGORIAS = {
    "Amora": {
        "Receita": ["Vendas", "Encomendas", "Outras receitas"],
        "Despesa": [
            "Matéria-prima e ingredientes",
            "Embalagens",
            "Aluguel comercial",
            "Energia elétrica",
            "Água",
            "Gás",
            "Funcionários",
            "Impostos e taxas",
            "Equipamentos e manutenção",
            "Transporte e entregas",
            "Marketing",
            "Outras despesas",
        ],
    },
    "Família": {
        "Receita": ["Renda", "Retirada recebida da Amora", "Outras entradas"],
        "Despesa": [
            "Mercado e alimentação",
            "Moradia e financiamento",
            "Energia elétrica",
            "Água",
            "Internet e telefone",
            "Transporte",
            "Saúde e farmácia",
            "Educação",
            "Compras pessoais",
            "Lazer",
            "Outras despesas",
        ],
    },
}


def moeda(valor):
    valor = float(valor or 0)
    return (
        f"R$ {valor:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def obter_config():
    obrigatorias = ["SUPABASE_URL", "APP_PASSWORD"]
    faltantes = [chave for chave in obrigatorias if not st.secrets.get(chave)]
    if not (st.secrets.get("SUPABASE_SECRET_KEY") or st.secrets.get("SUPABASE_SERVICE_ROLE_KEY")):
        faltantes.append("SUPABASE_SECRET_KEY (ou SUPABASE_SERVICE_ROLE_KEY)")
    return faltantes


def conectar():
    chave_servidor = (
        st.secrets.get("SUPABASE_SECRET_KEY")
        or st.secrets.get("SUPABASE_SERVICE_ROLE_KEY")
    )
    return create_client(
        st.secrets["SUPABASE_URL"],
        chave_servidor,
    )


def autenticar():
    if st.session_state.get("autenticado"):
        return True

    st.title("🍰 Amora Financeiro")
    st.caption("Acesso administrativo")
    with st.form("login_form"):
        senha = st.text_input("Senha de acesso", type="password")
        entrar = st.form_submit_button("Entrar", use_container_width=True)

    if entrar:
        senha_correta = str(st.secrets.get("APP_PASSWORD", ""))
        if senha_correta and hmac.compare_digest(senha, senha_correta):
            st.session_state["autenticado"] = True
            st.rerun()
        else:
            st.error("Senha incorreta.")
    return False


def buscar_movimentacoes(cliente, inicio=None, fim=None):
    consulta = (
        cliente.table("movimentacoes")
        .select("*")
        .eq("excluido", False)
        .order("data", desc=True)
        .order("created_at", desc=True)
    )
    if inicio:
        consulta = consulta.gte("data", inicio.isoformat())
    if fim:
        consulta = consulta.lte("data", fim.isoformat())
    resposta = consulta.execute()
    return resposta.data or []


def salvar_arquivo(cliente, arquivo, data_movimento):
    if arquivo is None:
        return None

    if arquivo.size > 15 * 1024 * 1024:
        raise ValueError("O comprovante ultrapassa o limite de 15 MB.")

    tipo = arquivo.type or "application/octet-stream"
    permitidos = {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/webp",
    }
    if tipo not in permitidos:
        raise ValueError("Envie somente PDF, JPG, PNG ou WEBP.")

    nome = re.sub(r"[^A-Za-z0-9._-]", "_", arquivo.name or "comprovante")
    caminho = f"{data_movimento}/{uuid.uuid4().hex}_{nome}"
    cliente.storage.from_(st.secrets.get("SUPABASE_BUCKET", BUCKET_DEFAULT)).upload(
        caminho,
        arquivo.getvalue(),
        {"content-type": tipo, "upsert": "false"},
    )
    return caminho


def registrar_movimentacao(cliente, dados, arquivo):
    caminho = salvar_arquivo(cliente, arquivo, dados["data"])
    dados["comprovante_path"] = caminho
    cliente.table("movimentacoes").insert(dados).execute()


def atualizar_movimentacao(cliente, registro_id, campos):
    cliente.table("movimentacoes").update(campos).eq("id", registro_id).execute()


def excluir_movimentacao(cliente, registro_id):
    cliente.table("movimentacoes").update({"excluido": True}).eq("id", registro_id).execute()


def baixar_comprovante(cliente, caminho):
    bucket = st.secrets.get("SUPABASE_BUCKET", BUCKET_DEFAULT)
    return cliente.storage.from_(bucket).download(caminho)


def dataframe_movimentos(registros):
    df = pd.DataFrame(registros)
    if not df.empty:
        df["valor"] = pd.to_numeric(df["valor"], errors="coerce").fillna(0)
        df["data"] = pd.to_datetime(df["data"], errors="coerce")
    return df


def nome_exibicao(row):
    if row.get("tipo") == "Transferência":
        origem = row.get("origem_unidade") or "Origem"
        destino = row.get("destino_unidade") or "Destino"
        return f"{origem} → {destino}"
    return row.get("unidade") or ""


def gerar_excel(registros, inicio, fim):
    df = dataframe_movimentos(registros)
    colunas = [
        "data", "tipo", "unidade", "descricao", "categoria", "valor",
        "status", "titular_conta", "conta_nome", "contraparte",
        "origem_unidade", "destino_unidade", "conta_origem",
        "conta_destino", "observacoes", "comprovante_path",
    ]
    if df.empty:
        base = pd.DataFrame(columns=colunas)
    else:
        base = df.reindex(columns=colunas).copy()
        base["data"] = base["data"].dt.strftime("%d/%m/%Y")
        base = base.rename(columns={
            "data": "Data",
            "tipo": "Tipo",
            "unidade": "Unidade",
            "descricao": "Descrição",
            "categoria": "Categoria",
            "valor": "Valor (R$)",
            "status": "Situação",
            "titular_conta": "Titular da conta utilizada",
            "conta_nome": "Conta utilizada",
            "contraparte": "Fornecedor / Destinatário",
            "origem_unidade": "Origem da transferência",
            "destino_unidade": "Destino da transferência",
            "conta_origem": "Conta de origem",
            "conta_destino": "Conta de destino",
            "observacoes": "Observações",
            "comprovante_path": "Arquivo do comprovante",
        })

    if not df.empty:
        amora_receitas = df[(df["tipo"] == "Receita") & (df["unidade"] == "Amora") & (df["status"] == "Recebido")]["valor"].sum()
        amora_despesas = df[(df["tipo"] == "Despesa") & (df["unidade"] == "Amora") & (df["status"] == "Pago")]["valor"].sum()
        familia_despesas = df[(df["tipo"] == "Despesa") & (df["unidade"] == "Família") & (df["status"] == "Pago")]["valor"].sum()
        retiradas = df[(df["tipo"] == "Transferência") & (df["origem_unidade"] == "Amora") & (df["destino_unidade"] == "Família") & (df["status"] == "Concluída")]["valor"].sum()
    else:
        amora_receitas = amora_despesas = familia_despesas = retiradas = 0

    resumo = pd.DataFrame([
        ["Período inicial", inicio.strftime("%d/%m/%Y")],
        ["Período final", fim.strftime("%d/%m/%Y")],
        ["Receitas recebidas da Amora", amora_receitas],
        ["Despesas pagas da Amora", amora_despesas],
        ["Resultado simplificado da Amora", amora_receitas - amora_despesas],
        ["Despesas pagas da Família", familia_despesas],
        ["Transferências concluídas Amora → Família", retiradas],
    ], columns=["Indicador", "Valor"])

    saida = io.BytesIO()
    with pd.ExcelWriter(saida, engine="openpyxl") as escritor:
        resumo.to_excel(escritor, index=False, sheet_name="Resumo")
        base.to_excel(escritor, index=False, sheet_name="Movimentações")
        if not df.empty:
            df[df["unidade"] == "Amora"].to_excel(escritor, index=False, sheet_name="Amora")
            df[df["unidade"] == "Família"].to_excel(escritor, index=False, sheet_name="Família")
            df[df["tipo"] == "Transferência"].to_excel(escritor, index=False, sheet_name="Transferências")
    saida.seek(0)
    return saida.getvalue()


def tela_dashboard(cliente):
    st.title("Visão geral")
    hoje = date.today()
    inicio_padrao = hoje.replace(day=1)
    c1, c2 = st.columns(2)
    inicio = c1.date_input("De", inicio_padrao, key="dash_inicio")
    fim = c2.date_input("Até", hoje, key="dash_fim")
    if inicio > fim:
        st.error("A data inicial não pode ser posterior à data final.")
        return

    registros = buscar_movimentacoes(cliente, inicio, fim)
    df = dataframe_movimentos(registros)
    if df.empty:
        st.info("Ainda não há movimentações neste período. Comece registrando uma receita ou despesa.")
        return

    receitas_amora = df[(df.tipo == "Receita") & (df.unidade == "Amora") & (df.status == "Recebido")].valor.sum()
    despesas_amora = df[(df.tipo == "Despesa") & (df.unidade == "Amora") & (df.status == "Pago")].valor.sum()
    despesas_familia = df[(df.tipo == "Despesa") & (df.unidade == "Família") & (df.status == "Pago")].valor.sum()
    retiradas = df[(df.tipo == "Transferência") & (df.origem_unidade == "Amora") & (df.destino_unidade == "Família") & (df.status == "Concluída")].valor.sum()
    despesas_familia_pagas_amora = df[(df.tipo == "Despesa") & (df.unidade == "Família") & (df.status == "Pago") & (df.titular_conta == "Amora")].valor.sum()
    pendentes = df[df.status.isin(["Pendente"])].valor.sum()

    m1, m2, m3 = st.columns(3)
    m1.metric("Receitas recebidas — Amora", moeda(receitas_amora))
    m2.metric("Despesas pagas — Amora", moeda(despesas_amora))
    m3.metric("Resultado simplificado", moeda(receitas_amora - despesas_amora))

    m4, m5, m6 = st.columns(3)
    m4.metric("Despesas pagas — Família", moeda(despesas_familia))
    m5.metric("Retiradas Amora → Família", moeda(retiradas))
    m6.metric("Despesas da Família pagas pela Amora", moeda(despesas_familia_pagas_amora))

    st.caption(f"Total de movimentações pendentes no período: {moeda(pendentes)}")
    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Despesas da Amora por categoria")
        grafico = df[(df.tipo == "Despesa") & (df.unidade == "Amora") & (df.status == "Pago")]
        if grafico.empty:
            st.info("Sem despesas pagas da Amora no período.")
        else:
            por_categoria = grafico.groupby("categoria")["valor"].sum().sort_values(ascending=False)
            st.bar_chart(por_categoria)
    with col2:
        st.subheader("Despesas da Família por categoria")
        grafico = df[(df.tipo == "Despesa") & (df.unidade == "Família") & (df.status == "Pago")]
        if grafico.empty:
            st.info("Sem despesas pagas da Família no período.")
        else:
            por_categoria = grafico.groupby("categoria")["valor"].sum().sort_values(ascending=False)
            st.bar_chart(por_categoria)

    st.subheader("Movimentações recentes")
    recentes = df.head(10).copy()
    recentes["data"] = recentes["data"].dt.strftime("%d/%m/%Y")
    recentes["valor"] = recentes["valor"].apply(moeda)
    recentes["Unidade"] = recentes.apply(nome_exibicao, axis=1)
    recentes = recentes[["data", "tipo", "Unidade", "descricao", "categoria", "valor", "status"]]
    recentes = recentes.rename(columns={
        "data": "Data", "tipo": "Tipo", "descricao": "Descrição",
        "categoria": "Categoria", "valor": "Valor", "status": "Situação",
    })
    st.dataframe(recentes, use_container_width=True, hide_index=True)


def tela_nova_movimentacao(cliente):
    st.title("Nova movimentação")
    st.caption("Registre receitas, despesas e transferências. Anexe o comprovante original quando houver.")

    with st.form("nova_movimentacao", clear_on_submit=True):
        tipo = st.selectbox("Tipo de movimentação", ["Despesa", "Receita", "Transferência"])
        data_mov = st.date_input("Data da movimentação", date.today())
        descricao = st.text_input("Descrição", placeholder="Ex.: Compra de farinha, venda de encomenda, retirada para casa")
        valor = st.number_input("Valor (R$)", min_value=0.01, value=10.00, step=1.00, format="%.2f")

        unidade = ""
        categoria = ""
        status = ""
        titular_conta = ""
        conta_nome = ""
        contraparte = ""
        origem_unidade = ""
        destino_unidade = ""
        conta_origem = ""
        conta_destino = ""

        if tipo in ["Receita", "Despesa"]:
            unidade = st.selectbox("A movimentação pertence a", ["Amora", "Família"])
            categoria_opcoes = CATEGORIAS[unidade][tipo]
            categoria = st.selectbox("Categoria", categoria_opcoes)
            if tipo == "Receita":
                status = st.selectbox("Situação", ["Recebido", "Pendente"])
            else:
                status = st.selectbox("Situação", ["Pago", "Pendente"])
            titular_conta = st.selectbox("Titular da conta utilizada", ["Amora", "Família", "Dinheiro / Caixa"])
            conta_nome = st.text_input("Qual conta ou meio foi utilizado?", placeholder="Ex.: Banco da Amora, conta pessoal, dinheiro")
            contraparte = st.text_input("Fornecedor / Cliente (opcional)")
        else:
            st.info("Transferências não entram como receita ou despesa operacional. Elas apenas movimentam dinheiro entre contas/unidades.")
            origem_unidade = st.selectbox("Sai de", ["Amora", "Família"])
            destino_unidade = st.selectbox(
                "Entra em",
                ["Amora", "Família"],
                index=1 if origem_unidade == "Amora" else 0,
            )
            conta_origem = st.text_input("Conta de origem", placeholder="Ex.: Conta bancária da Amora")
            conta_destino = st.text_input("Conta de destino", placeholder="Ex.: Conta pessoal")
            status = st.selectbox("Situação", ["Concluída", "Pendente"])
            categoria = "Retirada / transferência"

        observacoes = st.text_area("Observações (opcional)", placeholder="Informações adicionais")
        arquivo = st.file_uploader("Comprovante (opcional)", type=["pdf", "png", "jpg", "jpeg", "webp"])
        salvar = st.form_submit_button("Salvar movimentação", type="primary", use_container_width=True)

    if salvar:
        if not descricao.strip():
            st.error("Informe uma descrição.")
            return

        dados = {
            "data": data_mov.isoformat(),
            "tipo": tipo,
            "unidade": unidade if tipo != "Transferência" else "Transferência",
            "descricao": descricao.strip(),
            "categoria": categoria,
            "valor": float(valor),
            "status": status,
            "titular_conta": titular_conta or None,
            "conta_nome": conta_nome.strip() or None,
            "contraparte": contraparte.strip() or None,
            "origem_unidade": origem_unidade or None,
            "destino_unidade": destino_unidade or None,
            "conta_origem": conta_origem.strip() or None,
            "conta_destino": conta_destino.strip() or None,
            "observacoes": observacoes.strip() or None,
            "excluido": False,
        }
        try:
            registrar_movimentacao(cliente, dados, arquivo)
            st.success("Movimentação registrada com sucesso.")
            st.rerun()
        except Exception as erro:
            st.error(f"Não foi possível salvar. Verifique a conexão, o bucket de comprovantes e a configuração do banco. Detalhe: {erro}")


def tela_lancamentos(cliente):
    st.title("Lançamentos")
    hoje = date.today()
    c1, c2 = st.columns(2)
    inicio = c1.date_input("Data inicial", hoje.replace(day=1), key="lista_inicio")
    fim = c2.date_input("Data final", hoje, key="lista_fim")
    if inicio > fim:
        st.error("A data inicial não pode ser posterior à data final.")
        return
    registros = buscar_movimentacoes(cliente, inicio, fim)
    df = dataframe_movimentos(registros)
    if df.empty:
        st.info("Nenhum lançamento encontrado.")
        return

    filtro_unidade = st.selectbox("Filtrar unidade", ["Todas", "Amora", "Família", "Transferência"])
    filtro_tipo = st.selectbox("Filtrar tipo", ["Todos", "Receita", "Despesa", "Transferência"])
    if filtro_unidade != "Todas":
        if filtro_unidade == "Transferência":
            df = df[df.tipo == "Transferência"]
        else:
            df = df[(df.unidade == filtro_unidade) | ((df.tipo == "Transferência") & ((df.origem_unidade == filtro_unidade) | (df.destino_unidade == filtro_unidade)))]
    if filtro_tipo != "Todos":
        df = df[df.tipo == filtro_tipo]

    exibicao = df.copy()
    exibicao["data"] = exibicao["data"].dt.strftime("%d/%m/%Y")
    exibicao["valor"] = exibicao["valor"].apply(moeda)
    exibicao["Unidade"] = exibicao.apply(nome_exibicao, axis=1)
    exibicao = exibicao[["id", "data", "tipo", "Unidade", "descricao", "categoria", "valor", "status"]].rename(columns={
        "id": "ID", "data": "Data", "tipo": "Tipo", "descricao": "Descrição",
        "categoria": "Categoria", "valor": "Valor", "status": "Situação",
    })
    st.dataframe(exibicao, use_container_width=True, hide_index=True)

    st.divider()
    opcoes = {
        f"{r['data'].strftime('%d/%m/%Y')} | {r['descricao']} | {moeda(r['valor'])} | {r['tipo']}": r
        for _, r in df.iterrows()
    }
    if not opcoes:
        return
    selecionado = st.selectbox("Selecione um lançamento para corrigir, consultar ou excluir", list(opcoes.keys()))
    item = opcoes[selecionado]

    with st.expander("Corrigir dados do lançamento"):
        with st.form("editar_movimentacao"):
            nova_data = st.date_input("Data", item["data"].date(), key="edit_data")
            nova_descricao = st.text_input("Descrição", str(item.get("descricao") or ""), key="edit_desc")
            novo_valor = st.number_input("Valor (R$)", min_value=0.01, value=float(item["valor"]), step=1.0, key="edit_valor")
            nova_categoria = st.text_input("Categoria", str(item.get("categoria") or ""), key="edit_categoria")
            if item.get("tipo") == "Receita":
                opcoes_status = ["Recebido", "Pendente"]
            elif item.get("tipo") == "Despesa":
                opcoes_status = ["Pago", "Pendente"]
            else:
                opcoes_status = ["Concluída", "Pendente"]
            status_atual = item.get("status") or opcoes_status[0]
            indice_status = opcoes_status.index(status_atual) if status_atual in opcoes_status else 0
            novo_status = st.selectbox("Situação", opcoes_status, index=indice_status, key="edit_status")
            novas_observacoes = st.text_area("Observações", str(item.get("observacoes") or ""), key="edit_obs")
            salvar_edicao = st.form_submit_button("Salvar correções")
        if salvar_edicao:
            try:
                atualizar_movimentacao(cliente, item["id"], {
                    "data": nova_data.isoformat(),
                    "descricao": nova_descricao.strip(),
                    "valor": float(novo_valor),
                    "categoria": nova_categoria.strip() or None,
                    "status": novo_status.strip(),
                    "observacoes": novas_observacoes.strip() or None,
                })
                st.success("Correção salva.")
                st.rerun()
            except Exception as erro:
                st.error(f"Erro ao corrigir: {erro}")

    if item.get("comprovante_path"):
        try:
            dados_arquivo = baixar_comprovante(cliente, item["comprovante_path"])
            nome_arquivo = item["comprovante_path"].split("/")[-1]
            st.download_button("Baixar comprovante original", dados_arquivo, file_name=nome_arquivo)
        except Exception as erro:
            st.warning(f"Não foi possível carregar o comprovante: {erro}")

    with st.expander("Excluir lançamento"):
        st.warning("A exclusão é lógica: o registro deixa de aparecer nos relatórios, mas permanece no banco para preservar o histórico.")
        confirmar = st.checkbox("Confirmo que desejo excluir este lançamento.", key="confirmar_exclusao")
        if st.button("Excluir lançamento", type="primary", disabled=not confirmar):
            try:
                excluir_movimentacao(cliente, item["id"])
                st.success("Lançamento excluído.")
                st.rerun()
            except Exception as erro:
                st.error(f"Erro ao excluir: {erro}")


def tela_relatorios(cliente):
    st.title("Relatórios e Excel")
    hoje = date.today()
    c1, c2 = st.columns(2)
    inicio = c1.date_input("Período inicial", hoje.replace(day=1), key="rel_inicio")
    fim = c2.date_input("Período final", hoje, key="rel_fim")
    if inicio > fim:
        st.error("A data inicial não pode ser posterior à data final.")
        return
    registros = buscar_movimentacoes(cliente, inicio, fim)
    df = dataframe_movimentos(registros)
    st.write(f"**{len(registros)} movimentação(ões)** no período selecionado.")
    arquivo = gerar_excel(registros, inicio, fim)
    st.download_button(
        "📥 Baixar relatório Excel",
        data=arquivo,
        file_name=f"amora_financeiro_{inicio:%Y%m%d}_{fim:%Y%m%d}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )
    if not df.empty:
        st.subheader("Resumo por categoria")
        despesas = df[(df.tipo == "Despesa") & (df.status == "Pago")]
        if not despesas.empty:
            resumo = despesas.groupby(["unidade", "categoria"], as_index=False)["valor"].sum()
            st.dataframe(resumo.rename(columns={"unidade": "Unidade", "categoria": "Categoria", "valor": "Total (R$)"}), use_container_width=True, hide_index=True)


def main():
    faltantes = obter_config()
    if faltantes:
        st.title("🍰 Amora Financeiro")
        st.error("Configuração inicial incompleta.")
        st.write("Adicione estas chaves em **Streamlit Cloud → App settings → Secrets**:")
        st.code("\n".join(f"{chave} = \"...\"" for chave in faltantes))
        st.info("Consulte o README da pasta financeiro para configurar o Supabase e o acesso.")
        st.stop()

    if not autenticar():
        st.stop()

    try:
        cliente = conectar()
        # Teste simples da conexão e da tabela.
        cliente.table("movimentacoes").select("id").limit(1).execute()
    except Exception as erro:
        st.error("Não foi possível conectar ao Supabase. Confira as chaves e execute o arquivo schema.sql no SQL Editor do Supabase.")
        st.exception(erro)
        st.stop()

    st.sidebar.title("🍰 Amora Financeiro")
    st.sidebar.caption("Controle da empresa e da família")
    pagina = st.sidebar.radio(
        "Navegação",
        ["Visão geral", "Nova movimentação", "Lançamentos", "Relatórios / Excel"],
    )
    if st.sidebar.button("Sair"):
        st.session_state["autenticado"] = False
        st.rerun()

    if pagina == "Visão geral":
        tela_dashboard(cliente)
    elif pagina == "Nova movimentação":
        tela_nova_movimentacao(cliente)
    elif pagina == "Lançamentos":
        tela_lancamentos(cliente)
    else:
        tela_relatorios(cliente)

    st.sidebar.divider()
    st.sidebar.caption("Amora Financeiro • primeira versão")


if __name__ == "__main__":
    main()
