"""Camada de transformação, tipagem, regras de negócio e modelagem Star Schema do Novo CAGED.

Regras de Negócio explícitas:
  1. Salário/Hora Trabalhada: `salario_hora = ROUND(salario_mensal / (horas_contratuais * 4.33), 2)`
     (padrão CLT: 4,33 semanas/mês).
  2. Funil de Liderança (CBO 2002 + classificação textual do título da ocupação):
     - `DIRETORIA` (`is_lideranca = True`): CBO `11xxxx`/`12xxxx`/`13xxxx` ou título com diretor/superintendente/presidente.
     - `GERENCIA` (`is_lideranca = True`): CBO `14xxxx` ou título com gerente/coordenador/supervisor/chefe.
     - `ESPECIALISTA` (`is_lideranca = False`): CBO Grande Grupo 2 (ciências e artes).
     - `TECNICO` (`is_lideranca = False`): CBO Grande Grupo 3 (nível médio técnico).
     - `OPERACIONAL` (`is_lideranca = False`): demais grupos CBO.
  3. Higienização & Veracidade: descarte de salários <= 0 ou outliers (> R$ 100.000),
     horas contratuais fora de (0, 60], idades fora de [14, 100], saldos diferentes de {-1, 1}
     e padronização de nulos para `NAO_INFORMADO`.
  4. Alinhamento ODS 5 & 18 + LGPD: preserva `sexo` e `raca_cor` oficiais anonimizados para
     análise interseccional com supressão de grupos < 5 nas consultas analíticas (`HAVING >= 5`).
"""

from __future__ import annotations

import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

PROCESSED_DIR = Path("data/processed")
WEEKS_PER_MONTH = Decimal("4.33")

MACROSSETOR_BY_SECAO: dict[str, str] = {
    "A": "AGROPECUARIA",
    "B": "INDUSTRIA",
    "C": "INDUSTRIA",
    "D": "INDUSTRIA",
    "E": "INDUSTRIA",
    "F": "CONSTRUCAO",
    "G": "COMERCIO",
    "H": "SERVICOS",
    "I": "SERVICOS",
    "J": "SERVICOS",
    "K": "SERVICOS",
    "L": "SERVICOS",
    "M": "SERVICOS",
    "N": "SERVICOS",
    "O": "ADMINISTRACAO_PUBLICA",
    "P": "SERVICOS",
    "Q": "SERVICOS",
    "R": "SERVICOS",
    "S": "SERVICOS",
    "T": "SERVICOS",
    "U": "SERVICOS",
}

SEXO_NORMALIZED: dict[str, str] = {
    "1": "MASCULINO",
    "3": "FEMININO",
}

RACA_COR_NORMALIZED: dict[str, str] = {
    "1": "BRANCA",
    "2": "PRETA",
    "3": "PARDA",
    "4": "AMARELA",
    "5": "INDIGENA",
}

ESCOLARIDADE_GROUPS: dict[str, str] = {
    "1": "FUNDAMENTAL",
    "2": "FUNDAMENTAL",
    "3": "FUNDAMENTAL",
    "4": "FUNDAMENTAL",
    "5": "FUNDAMENTAL",
    "6": "MEDIO",
    "7": "MEDIO",
    "8": "SUPERIOR_INCOMPLETO",
    "9": "SUPERIOR_COMPLETO",
    "10": "POS_GRADUACAO",
    "11": "POS_GRADUACAO",
    "80": "POS_GRADUACAO",
}


def _normalize_ascii(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower().strip()


def parse_brl_decimal(value: str | float | int | None) -> float | None:
    """Converte decimal brasileiro ('2.500,90' ou '44,00') ou numérico para float com 2 casas."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return float(dec) if dec >= 0 else None

    cleaned = str(value).strip().replace("R$", "").replace(" ", "")
    if not cleaned:
        return None
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        dec = Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return float(dec) if dec >= 0 else None


def classify_age_bracket(age: int) -> str:
    """Deriva faixa_etaria a partir da idade válida (14..100)."""
    if age <= 24:
        return "14-24"
    if age <= 34:
        return "25-34"
    if age <= 44:
        return "35-44"
    if age <= 59:
        return "45-59"
    return "60+"


def classify_cbo_hierarchy(codigo_cbo: str, titulo_ocupacao: str) -> tuple[int, str, bool]:
    """Classifica ocupação CBO 2002 em (grande_grupo, nivel_hierarquico, is_lideranca)."""
    code = str(codigo_cbo or "").strip().zfill(6)
    grande_grupo = int(code[0]) if code and code[0].isdigit() else 9
    norm_title = _normalize_ascii(titulo_ocupacao)

    if code[:2] in ("11", "12", "13") or any(
        kw in norm_title for kw in ("diretor", "superintendente", "presidente", "dirigente")
    ):
        return grande_grupo, "DIRETORIA", True

    if code[:2] == "14" or grande_grupo == 1 or any(
        kw in norm_title for kw in ("gerente", "coordenador", "supervisor", "chefe de ")
    ):
        return grande_grupo, "GERENCIA", True

    if grande_grupo == 2:
        return grande_grupo, "ESPECIALISTA", False
    if grande_grupo == 3:
        return grande_grupo, "TECNICO", False
    return grande_grupo, "OPERACIONAL", False


def compute_hourly_wage(salario_mensal: float, horas_contratuais: float) -> float | None:
    """Regra de negócio: salario_hora = salario_mensal / (horas_contratuais * 4.33)."""
    if salario_mensal <= 0 or horas_contratuais <= 0:
        return None
    monthly_hours = Decimal(str(horas_contratuais)) * WEEKS_PER_MONTH
    hourly = (Decimal(str(salario_mensal)) / monthly_hours).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(hourly) if hourly > 0 else None


def transform_all(raw: dict[str, object]) -> dict[str, pd.DataFrame]:
    """Executa limpeza, tipagem, regras de negócio e constrói as 6 tabelas do Star Schema."""
    mov = raw["movimentacoes"].copy()
    metadados: dict = raw["metadados"]
    cbo_df: pd.DataFrame = raw["cbo_descricoes"].copy()

    # Limpeza e tipagem da tabela de movimentações
    mov["competencia"] = pd.to_numeric(mov["competênciamov"], errors="coerce")
    mov["codigo_uf"] = pd.to_numeric(mov["uf"], errors="coerce")
    mov["codigo_secao"] = mov["seção"].astype(str).str.strip().str.upper()
    mov["codigo_cbo"] = mov["cbo2002ocupação"].astype(str).str.strip().str.replace(r"\D", "", regex=True).str.zfill(6)
    mov["saldo_movimentacao"] = pd.to_numeric(mov["saldomovimentação"], errors="coerce")
    mov["idade"] = pd.to_numeric(mov["idade"], errors="coerce")
    mov["horas_contratuais"] = mov["horascontratuais"].map(parse_brl_decimal)
    mov["salario_mensal"] = mov["salário"].map(parse_brl_decimal)

    uf_meta: dict = metadados.get("uf", {})
    valid_ufs = {int(k) for k in uf_meta.keys() if str(k).isdigit()}
    secao_meta: dict = metadados.get("secao", {})

    mov = mov.dropna(
        subset=[
            "competencia",
            "codigo_uf",
            "saldo_movimentacao",
            "idade",
            "horas_contratuais",
            "salario_mensal",
        ]
    )
    mov["competencia"] = mov["competencia"].astype(int)
    mov["codigo_uf"] = mov["codigo_uf"].astype(int)
    mov["saldo_movimentacao"] = mov["saldo_movimentacao"].astype(int)
    mov["idade"] = mov["idade"].astype(int)

    # Aplicar regras estritas de veracidade
    mov = mov[
        mov["competencia"].between(202001, 203012)
        & mov["codigo_uf"].isin(valid_ufs)
        & mov["codigo_secao"].isin(set(secao_meta.keys()))
        & mov["saldo_movimentacao"].isin([-1, 1])
        & mov["idade"].between(14, 100)
        & (mov["horas_contratuais"] > 0)
        & (mov["horas_contratuais"] <= 60)
        & (mov["salario_mensal"] >= 300.0)
        & (mov["salario_mensal"] <= 100_000.0)
    ].copy()

    # Regra de negócio: Salário/Hora Trabalhada
    mov["salario_hora"] = [
        compute_hourly_wage(sal, hrs)
        for sal, hrs in zip(mov["salario_mensal"], mov["horas_contratuais"])
    ]
    mov = mov.dropna(subset=["salario_hora"]).copy()

    # Normalização categórica ODS 5 & 18 + tipo movimentação + porte
    mov["sexo_norm"] = mov["sexo"].astype(str).str.strip().map(SEXO_NORMALIZED).fillna("NAO_INFORMADO")
    mov["raca_cor_norm"] = mov["raçacor"].astype(str).str.strip().map(RACA_COR_NORMALIZED).fillna("NAO_INFORMADO")
    mov["faixa_etaria"] = mov["idade"].map(classify_age_bracket)
    mov["escolaridade_norm"] = (
        mov["graudeinstrução"].astype(str).str.strip().map(ESCOLARIDADE_GROUPS).fillna("NAO_INFORMADO")
    )

    tipo_mov_meta: dict = metadados.get("tipo_movimentacao", {})
    porte_meta: dict = metadados.get("tamestabjan", {})
    mov["tipo_movimentacao"] = (
        mov["tipomovimentação"].astype(str).str.strip().map(tipo_mov_meta).fillna("Não identificado").str.slice(0, 80)
    )
    mov["porte_estabelecimento"] = (
        mov["tamestabjan"].astype(str).str.strip().map(porte_meta).fillna("Não Informado").str.slice(0, 30)
    )

    # 1. dim_tempo
    comp_values = sorted(mov["competencia"].unique().tolist())
    tempo_rows = []
    for comp in comp_values:
        ano = comp // 100
        mes = comp % 100
        trimestre = (mes - 1) // 3 + 1
        tempo_rows.append(
            {
                "competencia": comp,
                "ano": ano,
                "mes": mes,
                "trimestre": trimestre,
                "data_referencia": date(ano, mes, 1).isoformat(),
            }
        )
    dim_tempo = pd.DataFrame(tempo_rows)

    # 2. dim_localidade
    loc_rows = []
    for uf_code_int in sorted(mov["codigo_uf"].unique().tolist()):
        info = uf_meta[str(uf_code_int)]
        loc_rows.append(
            {
                "codigo_uf": uf_code_int,
                "sigla_uf": info["sigla"],
                "nome_uf": info["nome"],
                "codigo_regiao": int(info["codigo_regiao"]),
                "regiao": info["regiao"].upper(),
            }
        )
    dim_localidade = pd.DataFrame(loc_rows)

    # 3. dim_setor_cnae
    setor_rows = []
    for sec in sorted(mov["codigo_secao"].unique().tolist()):
        setor_rows.append(
            {
                "codigo_secao": sec,
                "nome_secao": str(secao_meta.get(sec, "Outros"))[:120],
                "macrossetor": MACROSSETOR_BY_SECAO.get(sec, "OUTROS"),
            }
        )
    dim_setor_cnae = pd.DataFrame(setor_rows)

    # 4. dim_ocupacao_cbo (classificação lexical + estrutural de Funil de Liderança)
    cbo_lookup = dict(zip(cbo_df["codigo_cbo"], cbo_df["titulo_ocupacao"])) if not cbo_df.empty else {}
    cbo_rows = []
    for code in sorted(mov["codigo_cbo"].unique().tolist()):
        title = str(cbo_lookup.get(code, f"Ocupação CBO {code}"))[:180]
        grande_grupo, nivel, is_lid = classify_cbo_hierarchy(code, title)
        cbo_rows.append(
            {
                "codigo_cbo": code,
                "titulo_ocupacao": title,
                "grande_grupo": grande_grupo,
                "nivel_hierarquico": nivel,
                "is_lideranca": is_lid,
            }
        )
    dim_ocupacao_cbo = pd.DataFrame(cbo_rows)

    # 5. dim_perfil_demografico
    dim_perfil = (
        mov[["sexo_norm", "raca_cor_norm", "faixa_etaria", "escolaridade_norm"]]
        .drop_duplicates()
        .sort_values(["sexo_norm", "raca_cor_norm", "faixa_etaria", "escolaridade_norm"])
        .reset_index(drop=True)
    )
    dim_perfil.insert(0, "id_perfil", range(1, len(dim_perfil) + 1))
    dim_perfil = dim_perfil.rename(
        columns={
            "sexo_norm": "sexo",
            "raca_cor_norm": "raca_cor",
            "escolaridade_norm": "escolaridade",
        }
    )

    # 6. fato_movimentacoes_caged
    mov = mov.merge(
        dim_perfil,
        left_on=["sexo_norm", "raca_cor_norm", "faixa_etaria", "escolaridade_norm"],
        right_on=["sexo", "raca_cor", "faixa_etaria", "escolaridade"],
        how="inner",
    )
    mov = mov.reset_index(drop=True)
    fato = pd.DataFrame(
        {
            "id_movimentacao": range(1, len(mov) + 1),
            "competencia": mov["competencia"].astype(int),
            "codigo_uf": mov["codigo_uf"].astype(int),
            "codigo_secao": mov["codigo_secao"].astype(str),
            "codigo_cbo": mov["codigo_cbo"].astype(str),
            "id_perfil": mov["id_perfil"].astype(int),
            "saldo_movimentacao": mov["saldo_movimentacao"].astype(int),
            "tipo_movimentacao": mov["tipo_movimentacao"].astype(str),
            "porte_estabelecimento": mov["porte_estabelecimento"].astype(str),
            "idade": mov["idade"].astype(int),
            "horas_contratuais": mov["horas_contratuais"].round(2),
            "salario_mensal": mov["salario_mensal"].round(2),
            "salario_hora": mov["salario_hora"].round(2),
        }
    )

    return {
        "dim_tempo": dim_tempo,
        "dim_localidade": dim_localidade,
        "dim_setor_cnae": dim_setor_cnae,
        "dim_ocupacao_cbo": dim_ocupacao_cbo,
        "dim_perfil_demografico": dim_perfil,
        "fato_movimentacoes_caged": fato,
    }


def export_processed_data(
    transformed: dict[str, pd.DataFrame],
    processed_dir: Path = PROCESSED_DIR,
) -> dict[str, Path]:
    """Exporta as 6 tabelas do Star Schema para CSV em data/processed/."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    exported: dict[str, Path] = {}
    for table_name, df in transformed.items():
        path = processed_dir / f"{table_name}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        exported[table_name] = path
    return exported
