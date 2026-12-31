# -*- coding: utf-8 -*-
"""
Controle de Cobrança de Consórcio — Versão Web Completa (Streamlit)

Protótipo demonstrativo 100% navegador. Regras de negócio idênticas ao projeto
Delphi VCL original (protótipo não compilado), sem necessidade de RAD Studio,
Delphi, Pascal ou Windows.

Execução:
    streamlit run app.py
"""

from __future__ import annotations

import sqlite3
import shutil
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Configuração da página
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Controle de Cobrança de Consórcio — Web",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Caminhos e banco
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
SQL_DIR = ROOT / "sql"
WEB_DIR = Path(__file__).resolve().parent
DB_PATH = WEB_DIR / "consorcio.db"
DB_BACKUP_DIR = WEB_DIR / "backups"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@st.cache_resource
def init_db() -> None:
    """Cria o banco a partir do schema.sql e semeia com dados fictícios se vazio."""
    DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    schema = (SQL_DIR / "schema.sql").read_text(encoding="utf-8-sig")
    seed = (SQL_DIR / "dados_ficticios.sql").read_text(encoding="utf-8-sig")

    conn = get_conn()
    tabelas = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "cliente" not in tabelas:
        conn.executescript(schema)
    if conn.execute("SELECT COUNT(*) FROM cliente").fetchone()[0] == 0:
        conn.executescript(seed)
    conn.commit()
    conn.close()


init_db()

# ---------------------------------------------------------------------------
# Regras de domínio (idênticas ao Delphi)
# ---------------------------------------------------------------------------
LIMITE_RECENTE_PADRAO = 30
LIMITE_NEGOCIAR_PADRAO = 60


def classificar(dias_atraso: int, contemplada: int, lr: int, ln: int) -> str:
    if dias_atraso <= 0:
        return "EM_DIA"
    if dias_atraso <= lr:
        return "RECENTE"
    if dias_atraso <= ln:
        return "NEGOCIAR"
    return "JURIDICO" if contemplada else "EXCLUSAO"


def cor_situacao(situacao: str) -> str:
    return {
        "EM_DIA": "#198754",      # verde
        "RECENTE": "#808000",     # oliva
        "NEGOCIAR": "#C2410C",    # laranja
        "EXCLUSAO": "#DC2626",    # vermelho
        "JURIDICO": "#800000",    # vinho
    }.get(situacao, "#6B7280")


def fmt_moeda(centavos: int) -> str:
    c = abs(centavos)
    inteiro = f"{c // 100:,}".replace(",", ".")
    return f"R$ {inteiro},{c % 100:02d}"


def fmt_br(iso: str | None) -> str:
    if iso is None:
        return "—"
    # pandas pode trazer NaN (float) para valores NULL do SQLite
    if isinstance(iso, float):
        return "—"
    if not isinstance(iso, str) or not iso.strip():
        return "—"
    partes = iso.split("-")
    if len(partes) != 3:
        return iso
    y, m, d = partes
    return f"{d}/{m}/{y}"


# ---------------------------------------------------------------------------
# Consultas de negócio
# ---------------------------------------------------------------------------
def obter_config(conn: sqlite3.Connection) -> tuple[int, int]:
    row = conn.execute(
        "SELECT limite_recente, limite_negociar FROM config WHERE id = 1"
    ).fetchone()
    return int(row["limite_recente"]), int(row["limite_negociar"])


def salvar_config(conn: sqlite3.Connection, lr: int, ln: int) -> None:
    conn.execute(
        "UPDATE config SET limite_recente = ?, limite_negociar = ? WHERE id = 1",
        (lr, ln),
    )
    conn.commit()


def carregar_situacao(conn: sqlite3.Connection, lr: int, ln: int) -> list[dict]:
    """Retorna lista de cotas com situação calculada (espelho de vw_situacao)."""
    hoje = date.today().isoformat()
    cotas = conn.execute(
        """
        SELECT c.id AS cota_id, cl.nome, g.codigo AS grupo, c.numero AS cota,
               c.contemplada
        FROM cota c
        JOIN cliente cl ON cl.id = c.cliente_id
        JOIN grupo g ON g.id = c.grupo_id
        """
    ).fetchall()

    resultado = []
    for c in cotas:
        parcelas = conn.execute(
            """
            SELECT id, numero, vencimento, valor_centavos, pago_em
            FROM parcela
            WHERE cota_id = ? AND pago_em IS NULL
            ORDER BY vencimento, numero
            """,
            (c["cota_id"],),
        ).fetchall()

        vencidas = [p for p in parcelas if p["vencimento"] < hoje]
        if vencidas:
            mais_antiga = min(vencidas, key=lambda p: p["vencimento"])
            dias = (date.today() - date.fromisoformat(mais_antiga["vencimento"])).days
            total = sum(p["valor_centavos"] for p in vencidas)
            qtd = len(vencidas)
        else:
            dias = 0
            total = 0
            qtd = 0

        sit = classificar(dias, int(c["contemplada"]), lr, ln)

        resultado.append(
            {
                "cota_id": c["cota_id"],
                "nome": c["nome"],
                "grupo": c["grupo"],
                "cota": c["cota"],
                "contemplada": int(c["contemplada"]),
                "dias_atraso": dias,
                "parcelas_vencidas": qtd,
                "total_centavos": total,
                "situacao": sit,
            }
        )

    return sorted(resultado, key=lambda x: x["dias_atraso"], reverse=True)


def obter_detalhes_cota(conn: sqlite3.Connection, cota_id: int) -> dict | None:
    cota = conn.execute(
        """
        SELECT c.id, c.numero, c.contemplada, cl.nome AS cliente,
               cl.documento, cl.telefone, g.codigo AS grupo, g.bem
        FROM cota c
        JOIN cliente cl ON cl.id = c.cliente_id
        JOIN grupo g ON g.id = c.grupo_id
        WHERE c.id = ?
        """,
        (cota_id,),
    ).fetchone()
    if not cota:
        return None

    parcelas = conn.execute(
        """
        SELECT id, numero, vencimento, valor_centavos, pago_em
        FROM parcela
        WHERE cota_id = ?
        ORDER BY numero
        """,
        (cota_id,),
    ).fetchall()

    historico = conn.execute(
        """
        SELECT id, data, anotacao
        FROM cobranca
        WHERE cota_id = ?
        ORDER BY data DESC, id DESC
        """,
        (cota_id,),
    ).fetchall()

    return {
        "cota": dict(cota),
        "parcelas": [dict(p) for p in parcelas],
        "historico": [dict(h) for h in historico],
    }


def pagar_parcela(conn: sqlite3.Connection, parcela_id: int) -> bool:
    """Marca parcela como paga somente se ainda estiver em aberto."""
    cur = conn.execute(
        """
        UPDATE parcela
        SET pago_em = date('now','localtime')
        WHERE id = ? AND pago_em IS NULL
        """,
        (parcela_id,),
    )
    conn.commit()
    return cur.rowcount == 1


def pagar_todas_vencidas(conn: sqlite3.Connection, cota_id: int) -> int:
    """Paga todas as parcelas vencidas em aberto de uma cota."""
    hoje = date.today().isoformat()
    cur = conn.execute(
        """
        UPDATE parcela
        SET pago_em = date('now','localtime')
        WHERE cota_id = ? AND pago_em IS NULL AND vencimento < ?
        """,
        (cota_id, hoje),
    )
    conn.commit()
    return cur.rowcount


def reabrir_parcela(conn: sqlite3.Connection, parcela_id: int) -> bool:
    """Remove o pagamento de uma parcela (volta para em aberto)."""
    cur = conn.execute(
        """
        UPDATE parcela
        SET pago_em = NULL
        WHERE id = ? AND pago_em IS NOT NULL
        """,
        (parcela_id,),
    )
    conn.commit()
    return cur.rowcount == 1


def registrar_anotacao(conn: sqlite3.Connection, cota_id: int, anotacao: str) -> None:
    conn.execute(
        "INSERT INTO cobranca (cota_id, anotacao) VALUES (?, ?)",
        (cota_id, anotacao),
    )
    conn.commit()


def gerar_csv_juridico(conn: sqlite3.Connection, lr: int, ln: int) -> str:
    """CSV idêntico ao do script Python e da unit Pascal uRelatorio."""
    linhas = []
    linhas.append(
        "data_referencia;cota_id;cliente;documento;telefone;grupo;"
        "numero_cota;contemplada;dias_atraso;parcelas_vencidas;"
        "total_vencido_centavos;total_vencido_reais;parcelas_em_atraso;"
        "ultima_anotacao;orientacao"
    )

    hoje = date.today().isoformat()
    data_referencia = hoje

    cotas = carregar_situacao(conn, lr, ln)
    for c in cotas:
        if c["situacao"] != "JURIDICO":
            continue

        cad = conn.execute(
            """
            SELECT cl.documento, cl.telefone, g.codigo AS grupo, c.numero AS cota
            FROM cota c
            JOIN cliente cl ON cl.id = c.cliente_id
            JOIN grupo g ON g.id = c.grupo_id
            WHERE c.id = ?
            """,
            (c["cota_id"],),
        ).fetchone()

        parcelas = conn.execute(
            """
            SELECT numero, vencimento, valor_centavos
            FROM parcela
            WHERE cota_id = ? AND pago_em IS NULL AND vencimento < ?
            ORDER BY vencimento, numero
            """,
            (c["cota_id"], hoje),
        ).fetchall()

        desc_parcelas = "; ".join(
            f"nº {p['numero']} (venc. {fmt_br(p['vencimento'])}, "
            f"{fmt_moeda(p['valor_centavos'])})" for p in parcelas
        )

        ultima = conn.execute(
            """
            SELECT anotacao FROM cobranca
            WHERE cota_id = ? ORDER BY data DESC, id DESC LIMIT 1
            """,
            (c["cota_id"],),
        ).fetchone()
        ultima_anotacao = ultima["anotacao"] if ultima else ""

        def esc(s: str) -> str:
            s = s or ""
            if ";" in s or '"' in s or "\n" in s:
                return '"' + s.replace('"', '""') + '"'
            return s

        linha = ";".join(
            [
                esc(data_referencia),
                str(c["cota_id"]),
                esc(c["nome"]),
                esc(cad["documento"]),
                esc(cad["telefone"]),
                esc(cad["grupo"]),
                str(cad["cota"]),
                "Sim" if c["contemplada"] else "Não",
                str(c["dias_atraso"]),
                str(c["parcelas_vencidas"]),
                str(c["total_centavos"]),
                fmt_moeda(c["total_centavos"]),
                esc(desc_parcelas),
                esc(ultima_anotacao),
                "Sinalização automática - análise e decisão humanas",
            ]
        )
        linhas.append(linha)

    return "\r\n".join(linhas) + "\r\n"


# ---------------------------------------------------------------------------
# CRUD genérico
# ---------------------------------------------------------------------------
def listar_clientes(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM cliente ORDER BY nome").fetchall()]


def inserir_cliente(conn: sqlite3.Connection, nome: str, documento: str, telefone: str | None) -> None:
    conn.execute(
        "INSERT INTO cliente (nome, documento, telefone) VALUES (?, ?, ?)",
        (nome, documento, telefone or None),
    )
    conn.commit()


def atualizar_cliente(conn: sqlite3.Connection, cid: int, nome: str, documento: str, telefone: str | None) -> None:
    conn.execute(
        "UPDATE cliente SET nome = ?, documento = ?, telefone = ? WHERE id = ?",
        (nome, documento, telefone or None, cid),
    )
    conn.commit()


def excluir_cliente(conn: sqlite3.Connection, cid: int) -> None:
    conn.execute("DELETE FROM cliente WHERE id = ?", (cid,))
    conn.commit()


def listar_grupos(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM grupo ORDER BY codigo").fetchall()]


def inserir_grupo(conn: sqlite3.Connection, codigo: str, bem: str) -> None:
    conn.execute("INSERT INTO grupo (codigo, bem) VALUES (?, ?)", (codigo, bem))
    conn.commit()


def atualizar_grupo(conn: sqlite3.Connection, gid: int, codigo: str, bem: str) -> None:
    conn.execute("UPDATE grupo SET codigo = ?, bem = ? WHERE id = ?", (codigo, bem, gid))
    conn.commit()


def excluir_grupo(conn: sqlite3.Connection, gid: int) -> None:
    conn.execute("DELETE FROM grupo WHERE id = ?", (gid,))
    conn.commit()


def listar_cotas(conn: sqlite3.Connection) -> list[dict]:
    return [
        dict(r)
        for r in conn.execute(
            """
            SELECT c.id, c.numero, c.contemplada, cl.nome AS cliente,
                   g.codigo AS grupo
            FROM cota c
            JOIN cliente cl ON cl.id = c.cliente_id
            JOIN grupo g ON g.id = c.grupo_id
            ORDER BY c.numero
            """
        ).fetchall()
    ]


def inserir_cota(conn: sqlite3.Connection, cliente_id: int, grupo_id: int, numero: int, contemplada: int) -> None:
    conn.execute(
        "INSERT INTO cota (cliente_id, grupo_id, numero, contemplada) VALUES (?, ?, ?, ?)",
        (cliente_id, grupo_id, numero, contemplada),
    )
    conn.commit()


def atualizar_cota(conn: sqlite3.Connection, cid: int, cliente_id: int, grupo_id: int, numero: int, contemplada: int) -> None:
    conn.execute(
        "UPDATE cota SET cliente_id = ?, grupo_id = ?, numero = ?, contemplada = ? WHERE id = ?",
        (cliente_id, grupo_id, numero, contemplada, cid),
    )
    conn.commit()


def excluir_cota(conn: sqlite3.Connection, cid: int) -> None:
    conn.execute("DELETE FROM cota WHERE id = ?", (cid,))
    conn.commit()


def listar_parcelas(conn: sqlite3.Connection) -> list[dict]:
    return [
        dict(r)
        for r in conn.execute(
            """
            SELECT p.id, p.cota_id, p.numero, p.vencimento, p.valor_centavos,
                   p.pago_em, cl.nome AS cliente, c.numero AS cota_numero
            FROM parcela p
            JOIN cota c ON c.id = p.cota_id
            JOIN cliente cl ON cl.id = c.cliente_id
            ORDER BY p.vencimento, p.numero
            """
        ).fetchall()
    ]


def inserir_parcela(conn: sqlite3.Connection, cota_id: int, numero: int, vencimento: str, valor_centavos: int) -> None:
    conn.execute(
        """
        INSERT INTO parcela (cota_id, numero, vencimento, valor_centavos, pago_em)
        VALUES (?, ?, ?, ?, NULL)
        """,
        (cota_id, numero, vencimento, valor_centavos),
    )
    conn.commit()


def atualizar_parcela(conn: sqlite3.Connection, pid: int, cota_id: int, numero: int, vencimento: str, valor_centavos: int) -> None:
    conn.execute(
        """
        UPDATE parcela
        SET cota_id = ?, numero = ?, vencimento = ?, valor_centavos = ?
        WHERE id = ?
        """,
        (cota_id, numero, vencimento, valor_centavos, pid),
    )
    conn.commit()


def excluir_parcela(conn: sqlite3.Connection, pid: int) -> None:
    conn.execute("DELETE FROM parcela WHERE id = ?", (pid,))
    conn.commit()


# ---------------------------------------------------------------------------
# Backup / restauração
# ---------------------------------------------------------------------------
def fazer_backup() -> str | None:
    if not DB_PATH.exists():
        return None
    DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = DB_BACKUP_DIR / f"consorcio_backup_{timestamp}.db"
    shutil.copy2(DB_PATH, destino)
    return str(destino)


def listar_backups() -> list[Path]:
    if not DB_BACKUP_DIR.exists():
        return []
    return sorted(DB_BACKUP_DIR.glob("consorcio_backup_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)


def restaurar_backup(caminho: Path) -> None:
    shutil.copy2(caminho, DB_PATH)
    st.cache_resource.clear()


# ---------------------------------------------------------------------------
# Estado da sessão
# ---------------------------------------------------------------------------
if "pagina" not in st.session_state:
    st.session_state.pagina = "Dashboard"

if "mensagem" not in st.session_state:
    st.session_state.mensagem = None

if "tipo_mensagem" not in st.session_state:
    st.session_state.tipo_mensagem = "sucesso"


def mostrar_mensagem(texto: str, tipo: str = "sucesso"):
    st.session_state.mensagem = texto
    st.session_state.tipo_mensagem = tipo


def limpar_mensagem():
    st.session_state.mensagem = None
    st.session_state.tipo_mensagem = "sucesso"


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
st.sidebar.title("🧾 Controle de Consórcio")
st.sidebar.caption("Versão Web Completa — Navegador (Streamlit)")
st.sidebar.divider()

paginas = [
    "Dashboard",
    "Ficha da Cota",
    "Cadastros",
    "Relatório Jurídico (CSV)",
    "Config de Prazos",
    "Backup / Restauração",
]

# Usa key="pagina" para o Streamlit gerenciar o estado do radio nativamente.
# Isso evita o "glitch" de precisar clicar duas vezes para trocar de página.
st.sidebar.radio("Navegação", paginas, key="pagina")

st.sidebar.divider()
st.sidebar.caption("Regras de negócio idênticas ao Delphi VCL")
st.sidebar.caption("O sistema apenas sinaliza; a decisão é humana.")

conn = get_conn()
lr, ln = obter_config(conn)

# Exibe mensagem pendente (feedback de ações)
if st.session_state.mensagem:
    _msg = st.session_state.mensagem
    _tipo = st.session_state.tipo_mensagem
    if _tipo == "sucesso":
        st.success(_msg)
    elif _tipo == "erro":
        st.error(_msg)
    elif _tipo == "aviso":
        st.warning(_msg)
    else:
        st.info(_msg)
    limpar_mensagem()

# ---------------------------------------------------------------------------
# Dashboard / Tela Principal
# ---------------------------------------------------------------------------
if st.session_state.pagina == "Dashboard":
    st.title("Dashboard — Controle de Cobrança de Consórcio")
    st.caption(
        "O sistema sinaliza a situação de cada cota. A decisão de cobrança, "
        "negociação ou encaminhamento jurídico é sempre de uma pessoa."
    )

    # Filtros
    col_f1, col_f2, col_f3 = st.columns([2, 2, 1])
    with col_f1:
        busca = st.text_input("🔍 Buscar cliente", value="", placeholder="Nome do cliente...")
    with col_f2:
        opcoes_filtro = [
            "Todas as situações",
            "EM_DIA — Em dia",
            "RECENTE — Atraso recente",
            "NEGOCIAR — Negociar",
            "EXCLUSAO — Análise de exclusão",
            "JURIDICO — Análise jurídica",
        ]
        filtro = st.selectbox("Situação", opcoes_filtro, index=0)
    with col_f3:
        st.write("")
        st.write("")
        limpar = st.button("Limpar filtros", use_container_width=True)
        if limpar:
            st.session_state.pop("busca_dash", None)
            st.session_state.pop("filtro_dash", None)
            st.rerun()

    dados = carregar_situacao(conn, lr, ln)

    # Aplica busca
    if busca:
        dados = [d for d in dados if busca.lower() in d["nome"].lower()]

    # Aplica filtro
    if filtro != "Todas as situações":
        alvo = filtro.split(" — ")[0]
        dados = [d for d in dados if d["situacao"] == alvo]

    # Cards de resumo
    total_cotas = len(dados)
    total_em_dia = sum(1 for d in dados if d["situacao"] == "EM_DIA")
    total_atrasadas = sum(1 for d in dados if d["situacao"] != "EM_DIA")
    total_juridico = sum(1 for d in dados if d["situacao"] == "JURIDICO")
    total_exclusao = sum(1 for d in dados if d["situacao"] == "EXCLUSAO")
    total_centavos = sum(d["total_centavos"] for d in dados)

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total de cotas", total_cotas)
    c2.metric("Em dia", total_em_dia)
    c3.metric("Atrasadas", total_atrasadas)
    c4.metric("Jurídico", total_juridico)
    c5.metric("Exclusão", total_exclusao)
    c6.metric("Total vencido", fmt_moeda(total_centavos))

    st.divider()

    if not dados:
        st.info("Nenhuma cota encontrada com os filtros selecionados.")
    else:
        st.subheader("Grade de Cotas")
        df = pd.DataFrame(dados)
        df_exibir = df.rename(
            columns={
                "cota_id": "ID",
                "nome": "Cliente",
                "grupo": "Grupo",
                "cota": "Cota",
                "contemplada": "Contemplada",
                "dias_atraso": "Dias atraso",
                "parcelas_vencidas": "Parc. vencidas",
                "total_centavos": "Total vencido",
                "situacao": "Situação",
            }
        )
        df_exibir["Contemplada"] = df_exibir["Contemplada"].map({1: "Sim", 0: "Não"})
        df_exibir["Total vencido"] = df_exibir["Total vencido"].apply(fmt_moeda)

        st.dataframe(
            df_exibir[
                [
                    "ID",
                    "Cliente",
                    "Grupo",
                    "Cota",
                    "Contemplada",
                    "Parc. vencidas",
                    "Dias atraso",
                    "Total vencido",
                    "Situação",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

        st.caption(
            "Cores da Situação: verde (EM_DIA), oliva (RECENTE), laranja (NEGOCIAR), "
            "vermelho (EXCLUSAO), vinho (JURIDICO)."
        )

        # Ações rápidas por linha
        st.subheader("Ações Rápidas")
        cota_opcoes = {f"{d['nome']} — Cota {d['cota']} ({d['grupo']})": d["cota_id"] for d in dados}
        escolha_acao = st.selectbox("Selecionar cota para ação", list(cota_opcoes.keys()))
        cota_sel_id = cota_opcoes[escolha_acao]

        det = obter_detalhes_cota(conn, cota_sel_id)
        if det:
            vencidas_em_aberto = [
                p for p in det["parcelas"] if p["pago_em"] is None
            ]
            vencidas_atrasadas = [
                p for p in vencidas_em_aberto if p["vencimento"] < date.today().isoformat()
            ]

            col_a1, col_a2, col_a3 = st.columns(3)
            with col_a1:
                if vencidas_atrasadas:
                    opcoes_pagar = [
                        f"Parcela {p['numero']} (venc. {fmt_br(p['vencimento'])})"
                        for p in vencidas_atrasadas
                    ]
                    sel_pagar = st.selectbox("Pagar parcela", opcoes_pagar, key="pagar_dash")
                    if st.button("Confirmar pagamento", key="btn_pagar_dash", type="primary"):
                        pid = [p["id"] for p in vencidas_atrasadas][opcoes_pagar.index(sel_pagar)]
                        if pagar_parcela(conn, pid):
                            mostrar_mensagem("Parcela paga com sucesso!", "sucesso")
                            st.rerun()
                        else:
                            mostrar_mensagem("Não foi possível pagar a parcela.", "erro")
                else:
                    st.info("Não há parcelas vencidas para pagar.")
            with col_a2:
                if vencidas_atrasadas:
                    if st.button("Pagar TODAS as vencidas desta cota", key="btn_todas_dash"):
                        qtd = pagar_todas_vencidas(conn, cota_sel_id)
                        mostrar_mensagem(f"{qtd} parcela(s) paga(s) com sucesso.", "sucesso")
                        st.rerun()
                else:
                    st.info("Não há parcelas vencidas para pagamento em lote.")
            with col_a3:
                nova_ano = st.text_input("Nova anotação rápida", key="ano_dash")
                if st.button("Salvar anotação", key="btn_ano_dash"):
                    if nova_ano.strip():
                        registrar_anotacao(conn, cota_sel_id, nova_ano.strip())
                        mostrar_mensagem("Anotação salva.", "sucesso")
                        st.rerun()
                    else:
                        mostrar_mensagem("Digite uma anotação antes de salvar.", "aviso")

# ---------------------------------------------------------------------------
# Ficha da Cota
# ---------------------------------------------------------------------------
elif st.session_state.pagina == "Ficha da Cota":
    st.title("Ficha da Cota — Cobrança e Histórico")

    cotas = carregar_situacao(conn, lr, ln)
    if not cotas:
        st.warning("Não há cotas cadastradas.")
        st.stop()

    opcoes = {f"{c['nome']} — Cota {c['cota']} ({c['grupo']})": c["cota_id"] for c in cotas}
    escolha = st.selectbox("Selecionar cota", list(opcoes.keys()))
    cota_id = opcoes[escolha]

    det = obter_detalhes_cota(conn, cota_id)
    if not det:
        st.error("Cota não encontrada.")
        st.stop()

    cota = det["cota"]
    parcelas = det["parcelas"]
    historico = det["historico"]

    hoje = date.today().isoformat()
    vencidas_em_aberto = [p for p in parcelas if p["pago_em"] is None]
    vencidas_atrasadas = [p for p in vencidas_em_aberto if p["vencimento"] < hoje]
    dias_atraso = (
        (date.today() - date.fromisoformat(min(p["vencimento"] for p in vencidas_atrasadas))).days
        if vencidas_atrasadas else 0
    )
    total_vencido = sum(p["valor_centavos"] for p in vencidas_atrasadas)

    sit = classificar(dias_atraso, int(cota["contemplada"]), lr, ln)

    col1, col2 = st.columns([2, 1])
    with col1:
        st.subheader(f"{cota['cliente']}")
        st.write(f"Documento: {cota['documento'] or '—'}  |  Telefone: {cota['telefone'] or 'não informado'}")
        st.write(f"Grupo {cota['grupo']} · Cota nº {cota['numero']} · Contemplada: {'Sim' if cota['contemplada'] else 'Não'}")
        st.write(f"Bem: {cota['bem']}")
    with col2:
        st.markdown(
            f"<h3 style='color:{cor_situacao(sit)}'>{sit} — {dias_atraso} dia(s) de atraso</h3>",
            unsafe_allow_html=True,
        )
        st.write(f"{len(vencidas_atrasadas)} parcela(s) vencida(s) · {fmt_moeda(total_vencido)} vencido")

    st.divider()

    # Parcelas
    st.subheader("Parcelas da Cota")
    if parcelas:
        dfp = pd.DataFrame(
            [
                {
                    "ID": p["id"],
                    "Nº": p["numero"],
                    "Vencimento": fmt_br(p["vencimento"]),
                    "Valor": fmt_moeda(p["valor_centavos"]),
                    "Status": (
                        "Paga" if p["pago_em"] else
                        ("Vencida" if p["vencimento"] < hoje else "A vencer")
                    ),
                    "Pago em": fmt_br(p["pago_em"]),
                }
                for p in parcelas
            ]
        )
        st.dataframe(
            dfp[["ID", "Nº", "Vencimento", "Valor", "Status", "Pago em"]],
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("### Baixa de pagamento")
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            if vencidas_atrasadas:
                opcoes_pagar = [
                    f"Parcela {p['numero']} (venc. {fmt_br(p['vencimento'])})"
                    for p in vencidas_atrasadas
                ]
                escolha_pagar = st.selectbox("Pagar parcela selecionada", opcoes_pagar)
                if st.button("Confirmar pagamento da parcela", type="primary"):
                    pid = [p["id"] for p in vencidas_atrasadas][opcoes_pagar.index(escolha_pagar)]
                    if pagar_parcela(conn, pid):
                        mostrar_mensagem("Parcela paga com sucesso!", "sucesso")
                        st.rerun()
                    else:
                        mostrar_mensagem("Não foi possível pagar (parcela já paga?).", "erro")
            else:
                st.info("Não há parcelas vencidas em aberto para pagar.")

        # Parcelas pagas podem ser reabertas
        parcelas_pagas = [p for p in parcelas if p["pago_em"] is not None]
        if parcelas_pagas:
            st.markdown("### Reabrir parcela paga")
            opcoes_reabrir = [
                f"Parcela {p['numero']} (paga em {fmt_br(p['pago_em'])})"
                for p in parcelas_pagas
            ]
            escolha_reabrir = st.selectbox("Reabrir parcela", opcoes_reabrir)
            if st.button("Confirmar reabertura"):
                pid = [p["id"] for p in parcelas_pagas][opcoes_reabrir.index(escolha_reabrir)]
                if reabrir_parcela(conn, pid):
                    mostrar_mensagem("Parcela reaberta (volta para em aberto).", "sucesso")
                    st.rerun()
                else:
                    mostrar_mensagem("Não foi possível reabrir a parcela.", "erro")

        with col_p2:
            if vencidas_atrasadas:
                if st.button("Pagar TODAS as vencidas desta cota", type="secondary"):
                    qtd = pagar_todas_vencidas(conn, cota_id)
                    mostrar_mensagem(f"{qtd} parcela(s) paga(s) com sucesso.", "sucesso")
                    st.rerun()
            else:
                st.info("Não há parcelas vencidas para pagamento em lote.")
    else:
        st.info("Esta cota não possui parcelas cadastradas.")

    st.divider()

    # Histórico
    st.subheader("Histórico de Cobrança")
    if historico:
        for h in historico:
            st.write(f"**{fmt_br(h['data'])}** — {h['anotacao']}")
    else:
        st.info("Sem histórico de cobrança.")

    st.markdown("### Nova anotação")
    nova_anotacao = st.text_area("Digite a anotação de contato / negociação", height=120)
    if st.button("Salvar anotação"):
        if nova_anotacao.strip():
            registrar_anotacao(conn, cota_id, nova_anotacao.strip())
            mostrar_mensagem("Anotação salva com sucesso.", "sucesso")
            st.rerun()
        else:
            mostrar_mensagem("Digite uma anotação antes de salvar.", "aviso")

# ---------------------------------------------------------------------------
# Cadastros
# ---------------------------------------------------------------------------
elif st.session_state.pagina == "Cadastros":
    st.title("Cadastros — Clientes, Grupos, Cotas e Parcelas")

    aba = st.tabs(["Clientes", "Grupos", "Cotas", "Parcelas"])

    # --- Clientes ---
    with aba[0]:
        st.subheader("Clientes")
        with st.form("form_cliente", clear_on_submit=True):
            nome = st.text_input("Nome completo")
            doc = st.text_input("Documento (único)")
            tel = st.text_input("Telefone (opcional)")
            colb1, colb2 = st.columns(2)
            salvar = colb1.form_submit_button("Salvar", type="primary")
            if salvar:
                if not nome or not doc:
                    st.error("Nome e documento são obrigatórios.")
                else:
                    try:
                        inserir_cliente(conn, nome, doc, tel)
                        mostrar_mensagem("Cliente cadastrado com sucesso.", "sucesso")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        mostrar_mensagem("Documento já existe.", "erro")

        st.divider()
        dfc = pd.DataFrame(listar_clientes(conn))
        if not dfc.empty:
            dfc["telefone"] = dfc["telefone"].fillna("—")
            st.dataframe(dfc, use_container_width=True, hide_index=True)

            st.markdown("### Editar / Excluir Cliente")
            col_e1, col_e2, col_e3 = st.columns(3)
            with col_e1:
                cid_ed = st.number_input("ID do cliente", min_value=1, step=1, key="cid_ed")
            with col_e2:
                nome_ed = st.text_input("Novo nome", key="nome_ed")
            with col_e3:
                doc_ed = st.text_input("Novo documento", key="doc_ed")
            tel_ed = st.text_input("Novo telefone", key="tel_ed")
            col_u1, col_u2 = st.columns(2)
            if col_u1.button("Atualizar cliente"):
                try:
                    atualizar_cliente(conn, int(cid_ed), nome_ed, doc_ed, tel_ed)
                    mostrar_mensagem("Cliente atualizado.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError:
                    mostrar_mensagem("Documento já existe.", "erro")
            if col_u2.button("Excluir cliente", type="secondary"):
                try:
                    excluir_cliente(conn, int(cid_ed))
                    mostrar_mensagem("Cliente excluído.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Não é possível excluir (dependências): {e}", "erro")

    # --- Grupos ---
    with aba[1]:
        st.subheader("Grupos")
        with st.form("form_grupo", clear_on_submit=True):
            codigo = st.text_input("Código do grupo (único)")
            bem = st.text_input("Bem")
            if st.form_submit_button("Salvar grupo", type="primary"):
                if not codigo or not bem:
                    st.error("Código e bem são obrigatórios.")
                else:
                    try:
                        inserir_grupo(conn, codigo, bem)
                        mostrar_mensagem("Grupo cadastrado com sucesso.", "sucesso")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        mostrar_mensagem("Código já existe.", "erro")

        st.divider()
        dfg = pd.DataFrame(listar_grupos(conn))
        if not dfg.empty:
            st.dataframe(dfg, use_container_width=True, hide_index=True)

            st.markdown("### Editar / Excluir Grupo")
            col_g1, col_g2, col_g3 = st.columns(3)
            with col_g1:
                gid_ed = st.number_input("ID do grupo", min_value=1, step=1, key="gid_ed")
            with col_g2:
                cod_ed = st.text_input("Novo código", key="cod_ed")
            with col_g3:
                bem_ed = st.text_input("Novo bem", key="bem_ed")
            col_gu1, col_gu2 = st.columns(2)
            if col_gu1.button("Atualizar grupo"):
                try:
                    atualizar_grupo(conn, int(gid_ed), cod_ed, bem_ed)
                    mostrar_mensagem("Grupo atualizado.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError:
                    mostrar_mensagem("Código já existe.", "erro")
            if col_gu2.button("Excluir grupo", type="secondary"):
                try:
                    excluir_grupo(conn, int(gid_ed))
                    mostrar_mensagem("Grupo excluído.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Não é possível excluir (dependências): {e}", "erro")

    # --- Cotas ---
    with aba[2]:
        st.subheader("Cotas")
        clientes = conn.execute("SELECT id, nome FROM cliente ORDER BY nome").fetchall()
        grupos = conn.execute("SELECT id, codigo FROM grupo ORDER BY codigo").fetchall()

        with st.form("form_cota", clear_on_submit=True):
            cli = st.selectbox("Cliente", [f"{c['nome']} (ID {c['id']})" for c in clientes])
            grp = st.selectbox("Grupo", [f"{g['codigo']} (ID {g['id']})" for g in grupos])
            numero = st.number_input("Número da cota", min_value=1, step=1)
            contemplada = st.checkbox("Contemplada")
            if st.form_submit_button("Salvar cota", type="primary"):
                cli_id = int(cli.split("ID ")[-1].rstrip(")"))
                grp_id = int(grp.split("ID ")[-1].rstrip(")"))
                try:
                    inserir_cota(conn, cli_id, grp_id, int(numero), 1 if contemplada else 0)
                    mostrar_mensagem("Cota cadastrada com sucesso.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Erro ao cadastrar cota: {e}", "erro")

        st.divider()
        dfcot = pd.DataFrame(listar_cotas(conn))
        if not dfcot.empty:
            dfcot["contemplada"] = dfcot["contemplada"].map({1: "Sim", 0: "Não"})
            st.dataframe(dfcot, use_container_width=True, hide_index=True)

            st.markdown("### Editar / Excluir Cota")
            col_c1, col_c2, col_c3, col_c4 = st.columns(4)
            with col_c1:
                cid_cot = st.number_input("ID da cota", min_value=1, step=1, key="cid_cot")
            with col_c2:
                cli_cot = st.selectbox("Cliente", [f"{c['nome']} (ID {c['id']})" for c in clientes], key="cli_cot")
            with col_c3:
                grp_cot = st.selectbox("Grupo", [f"{g['codigo']} (ID {g['id']})" for g in grupos], key="grp_cot")
            with col_c4:
                num_cot = st.number_input("Número", min_value=1, step=1, key="num_cot")
            cont_cot = st.checkbox("Contemplada", key="cont_cot")
            col_cu1, col_cu2 = st.columns(2)
            if col_cu1.button("Atualizar cota"):
                try:
                    cli_id_c = int(cli_cot.split("ID ")[-1].rstrip(")"))
                    grp_id_c = int(grp_cot.split("ID ")[-1].rstrip(")"))
                    atualizar_cota(conn, int(cid_cot), cli_id_c, grp_id_c, int(num_cot), 1 if cont_cot else 0)
                    mostrar_mensagem("Cota atualizada.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Erro ao atualizar: {e}", "erro")
            if col_cu2.button("Excluir cota", type="secondary"):
                try:
                    excluir_cota(conn, int(cid_cot))
                    mostrar_mensagem("Cota excluída.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Não é possível excluir (dependências): {e}", "erro")

    # --- Parcelas ---
    with aba[3]:
        st.subheader("Parcelas")
        cotas_lista = conn.execute(
            """
            SELECT c.id, cl.nome || ' — Cota ' || c.numero || ' (' || g.codigo || ')' AS rotulo
            FROM cota c
            JOIN cliente cl ON cl.id = c.cliente_id
            JOIN grupo g ON g.id = c.grupo_id
            ORDER BY c.numero
            """
        ).fetchall()

        with st.form("form_parcela", clear_on_submit=True):
            cota_sel = st.selectbox("Cota", [f"{c['id']} — {c['rotulo']}" for c in cotas_lista])
            num_parc = st.number_input("Número da parcela", min_value=1, step=1)
            venc = st.date_input("Vencimento", value=date.today())
            valor = st.text_input("Valor (ex: 850,00)", value="850,00")
            if st.form_submit_button("Salvar parcela", type="primary"):
                cota_id_parc = int(cota_sel.split(" — ")[0])
                try:
                    valor_centavos = int(float(valor.replace(".", "").replace(",", "")) * 100)
                    if valor_centavos <= 0:
                        raise ValueError
                except ValueError:
                    st.error("Valor inválido. Use formato 850,00.")
                    st.stop()
                try:
                    inserir_parcela(conn, cota_id_parc, int(num_parc), venc.isoformat(), valor_centavos)
                    mostrar_mensagem("Parcela cadastrada com sucesso.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Erro ao cadastrar parcela: {e}", "erro")

        st.divider()
        dfparc = pd.DataFrame(listar_parcelas(conn))
        if not dfparc.empty:
            dfparc["Vencimento"] = dfparc["vencimento"].apply(fmt_br)
            dfparc["Valor"] = dfparc["valor_centavos"].apply(fmt_moeda)
            dfparc["Pago em"] = dfparc["pago_em"].apply(fmt_br)
            st.dataframe(
                dfparc[["id", "cota_id", "numero", "Vencimento", "Valor", "Pago em"]],
                use_container_width=True,
                hide_index=True,
            )

            st.markdown("### Editar / Excluir Parcela")
            col_p1, col_p2, col_p3, col_p4 = st.columns(4)
            with col_p1:
                pid_ed = st.number_input("ID da parcela", min_value=1, step=1, key="pid_ed")
            with col_p2:
                cota_p_ed = st.selectbox("Cota", [f"{c['id']} — {c['rotulo']}" for c in cotas_lista], key="cota_p_ed")
            with col_p3:
                num_p_ed = st.number_input("Número", min_value=1, step=1, key="num_p_ed")
            with col_p4:
                venc_p_ed = st.date_input("Vencimento", value=date.today(), key="venc_p_ed")
            val_p_ed = st.text_input("Valor", key="val_p_ed")
            col_pu1, col_pu2 = st.columns(2)
            if col_pu1.button("Atualizar parcela"):
                try:
                    v_cent = int(float(val_p_ed.replace(".", "").replace(",", "")) * 100) if val_p_ed else 0
                    cota_id_p = int(cota_p_ed.split(" — ")[0])
                    atualizar_parcela(conn, int(pid_ed), cota_id_p, int(num_p_ed), venc_p_ed.isoformat(), v_cent)
                    mostrar_mensagem("Parcela atualizada.", "sucesso")
                    st.rerun()
                except ValueError:
                    mostrar_mensagem("Valor inválido.", "erro")
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Erro ao atualizar: {e}", "erro")
            if col_pu2.button("Excluir parcela", type="secondary"):
                try:
                    excluir_parcela(conn, int(pid_ed))
                    mostrar_mensagem("Parcela excluída.", "sucesso")
                    st.rerun()
                except sqlite3.IntegrityError as e:
                    mostrar_mensagem(f"Não é possível excluir (dependências): {e}", "erro")

# ---------------------------------------------------------------------------
# Relatório Jurídico
# ---------------------------------------------------------------------------
elif st.session_state.pagina == "Relatório Jurídico (CSV)":
    st.title("Relatório Jurídico — Exportar CSV")

    st.caption(
        "Lista apenas cotas com situação JURIDICO (atraso ≥ 61 dias e contemplada). "
        "O sistema apenas sinaliza; a decisão de encaminhamento é humana."
    )

    csv = gerar_csv_juridico(conn, lr, ln)
    qtd_linhas = max(0, len(csv.splitlines()) - 1)

    col_r1, col_r2 = st.columns([2, 1])
    with col_r1:
        st.metric("Cotas sinalizadas para o jurídico", qtd_linhas)
    with col_r2:
        st.download_button(
            label="📥 Baixar relatório jurídico (CSV)",
            data=csv.encode("utf-8-sig"),
            file_name="relatorio_juridico.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.divider()
    st.subheader("Pré-visualização")
    if qtd_linhas > 0:
        import io as _io

        dfj = pd.read_csv(_io.StringIO(csv), sep=";")
        st.dataframe(dfj, use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma cota em situação JURIDICO no momento.")

# ---------------------------------------------------------------------------
# Config de Prazos
# ---------------------------------------------------------------------------
elif st.session_state.pagina == "Config de Prazos":
    st.title("Parâmetros de Prazo (config)")

    st.caption(
        "Os prazos definem os limites de classificação. Lembre-se: o sistema apenas "
        "SINALIZA. Nenhuma cota é excluída, protocolada ou recebe mensagem automática — "
        "a decisão é sempre de uma pessoa."
    )

    novo_lr = st.number_input(
        "limite_recente (dias)",
        min_value=0,
        value=lr,
        step=1,
    )
    novo_ln = st.number_input(
        "limite_negociar (dias)",
        min_value=0,
        value=ln,
        step=1,
    )

    if st.button("Salvar prazos", type="primary"):
        if novo_ln < novo_lr:
            st.error("O limite_negociar deve ser maior ou igual ao limite_recente.")
        else:
            salvar_config(conn, int(novo_lr), int(novo_ln))
            lr, ln = int(novo_lr), int(novo_ln)
            mostrar_mensagem("Prazos atualizados com sucesso.", "sucesso")
            st.rerun()

    st.divider()
    st.subheader("Classificação atual")
    st.write(
        f"0 → EM_DIA · 1 a {lr} → RECENTE · "
        f"{lr + 1} a {ln} → NEGOCIAR · "
        f">{ln} não contemplada → EXCLUSAO · "
        f">{ln} contemplada → JURIDICO"
    )

# ---------------------------------------------------------------------------
# Backup / Restauração
# ---------------------------------------------------------------------------
elif st.session_state.pagina == "Backup / Restauração":
    st.title("Backup / Restauração do Banco")

    st.caption("Faça backup do banco SQLite e restaure backups anteriores quando necessário.")

    col_b1, col_b2 = st.columns(2)
    with col_b1:
        st.subheader("Criar Backup")
        if st.button("Fazer backup agora", type="primary"):
            caminho = fazer_backup()
            if caminho:
                mostrar_mensagem(f"Backup criado: {caminho}", "sucesso")
                st.rerun()
            else:
                mostrar_mensagem("Não foi possível criar backup (banco não encontrado).", "erro")

    with col_b2:
        st.subheader("Restaurar Backup")
        backups = listar_backups()
        if backups:
            opcoes_bk = {b.name: str(b) for b in backups}
            sel_bk = st.selectbox("Selecionar backup", list(opcoes_bk.keys()))
            if st.button("Restaurar backup selecionado", type="secondary"):
                restaurar_backup(Path(opcoes_bk[sel_bk]))
                mostrar_mensagem("Backup restaurado. Recarregue a página.", "sucesso")
                st.rerun()
        else:
            st.info("Nenhum backup disponível.")

    st.divider()
    st.subheader("Backups Disponíveis")
    if backups:
        for b in backups:
            st.write(f"📄 {b.name} — {b.stat().st_size / 1024:.1f} KB")
    else:
        st.info("Nenhum backup encontrado.")

# ---------------------------------------------------------------------------
# Rodapé
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    "Versão Web Completa — Streamlit (navegador). Regras de negócio idênticas ao "
    "projeto Delphi VCL original. Banco SQLite local: consorcio.db"
)
conn.close()
