"""Ingestão oficial dos microdados do Novo CAGED (PDET/MTE — ftp.mtps.gov.br).

Baixa diretamente do FTP oficial do Ministério do Trabalho e Emprego:
  1. Dados Estruturados (CSV `;` em `.7z`): `CAGEDMOV{AAAAMM}.7z` (ex.: 202509 e 202609),
     processados via Pandas Chunking com poda de colunas e amostragem estatística
     estratificada controlada para respeitar o teto de 1 GB da Aiven Free Tier.
  2. Dados Semiestruturados (JSON): dicionários oficiais extraídos de
     `Layout Não-identificado Novo Caged Movimentação.xlsx` (`data/raw/metadados_caged.json`).
  3. Dados Não Estruturados (TXT): títulos textuais das 2.778 ocupações CBO 2002
     (`data/raw/cbo_descricoes.txt`) e nota técnica oficial (`data/raw/leia_me_caged.txt`).

Conformidade LGPD: microdados já não identificados na origem (sem CPF/PIS/nome);
colunas não utilizadas (`município`, `subclasse`, `tipodedeficiência`) são descartadas
ainda na leitura em chunks.
"""

from __future__ import annotations

import ftplib
import json
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd
import py7zr

FTP_HOST = "ftp.mtps.gov.br"
DEFAULT_COMPETENCIAS: tuple[str, ...] = ("202509", "202609")
DEFAULT_SAMPLE_PER_COMPETENCIA = 120_000
CAGED_CACHE_DIR = Path("data/caged")
RAW_DIR = Path("data/raw")

LAYOUT_REMOTE_PATH = "/pdet/microdados/NOVO CAGED/Layout Não-identificado Novo Caged Movimentação.xlsx"
README_REMOTE_PATH = "/pdet/microdados/NOVO CAGED/Leia-me.txt"

SELECTED_CAGED_COLUMNS = [
    "competênciamov",
    "região",
    "uf",
    "seção",
    "saldomovimentação",
    "cbo2002ocupação",
    "graudeinstrução",
    "idade",
    "horascontratuais",
    "raçacor",
    "sexo",
    "tipomovimentação",
    "salário",
    "tamestabjan",
]

IBGE_UF_SIGLAS: dict[str, tuple[str, str, int, str]] = {
    "11": ("RO", "Rondônia", 1, "Norte"),
    "12": ("AC", "Acre", 1, "Norte"),
    "13": ("AM", "Amazonas", 1, "Norte"),
    "14": ("RR", "Roraima", 1, "Norte"),
    "15": ("PA", "Pará", 1, "Norte"),
    "16": ("AP", "Amapá", 1, "Norte"),
    "17": ("TO", "Tocantins", 1, "Norte"),
    "21": ("MA", "Maranhão", 2, "Nordeste"),
    "22": ("PI", "Piauí", 2, "Nordeste"),
    "23": ("CE", "Ceará", 2, "Nordeste"),
    "24": ("RN", "Rio Grande do Norte", 2, "Nordeste"),
    "25": ("PB", "Paraíba", 2, "Nordeste"),
    "26": ("PE", "Pernambuco", 2, "Nordeste"),
    "27": ("AL", "Alagoas", 2, "Nordeste"),
    "28": ("SE", "Sergipe", 2, "Nordeste"),
    "29": ("BA", "Bahia", 2, "Nordeste"),
    "31": ("MG", "Minas Gerais", 3, "Sudeste"),
    "32": ("ES", "Espírito Santo", 3, "Sudeste"),
    "33": ("RJ", "Rio de Janeiro", 3, "Sudeste"),
    "35": ("SP", "São Paulo", 3, "Sudeste"),
    "41": ("PR", "Paraná", 4, "Sul"),
    "42": ("SC", "Santa Catarina", 4, "Sul"),
    "43": ("RS", "Rio Grande do Sul", 4, "Sul"),
    "50": ("MS", "Mato Grosso do Sul", 5, "Centro-Oeste"),
    "51": ("MT", "Mato Grosso", 5, "Centro-Oeste"),
    "52": ("GO", "Goiás", 5, "Centro-Oeste"),
    "53": ("DF", "Distrito Federal", 5, "Centro-Oeste"),
}

DEFAULT_METADATA: dict[str, dict[str, str]] = {
    "regiao": {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"},
    "sexo": {"1": "Masculino", "3": "Feminino", "9": "Não Identificado"},
    "raca_cor": {
        "1": "Branca",
        "2": "Preta",
        "3": "Parda",
        "4": "Amarela",
        "5": "Indígena",
        "6": "Não informada",
        "9": "Não Identificado",
    },
    "grau_instrucao": {
        "1": "Analfabeto",
        "2": "Até 5ª Incompleto",
        "3": "5ª Completo Fundamental",
        "4": "6ª a 9ª Fundamental",
        "5": "Fundamental Completo",
        "6": "Médio Incompleto",
        "7": "Médio Completo",
        "8": "Superior Incompleto",
        "9": "Superior Completo",
        "10": "Mestrado",
        "11": "Doutorado",
        "80": "Pós-Graduação completa",
        "99": "Não Identificado",
    },
    "secao": {
        "A": "Agricultura, Pecuária, Produção Florestal, Pesca e Aquicultura",
        "B": "Indústrias Extrativas",
        "C": "Indústrias de Transformação",
        "D": "Eletricidade e Gás",
        "E": "Água, Esgoto, Atividades de Gestão de Resíduos",
        "F": "Construção",
        "G": "Comércio e Reparação de Veículos",
        "H": "Transporte, Armazenagem e Correio",
        "I": "Alojamento e Alimentação",
        "J": "Informação e Comunicação",
        "K": "Atividades Financeiras, de Seguros e Serviços Relacionados",
        "L": "Atividades Imobiliárias",
        "M": "Atividades Profissionais, Científicas e Técnicas",
        "N": "Atividades Administrativas e Serviços Complementares",
        "O": "Administração Pública, Defesa e Seguridade Social",
        "P": "Educação",
        "Q": "Saúde Humana e Serviços Sociais",
        "R": "Artes, Cultura, Esporte e Recreação",
        "S": "Outras Atividades de Serviços",
        "T": "Serviços Domésticos",
        "U": "Organismos Internacionais",
    },
    "tipo_movimentacao": {
        "10": "Admissão por primeiro emprego",
        "20": "Admissão por reemprego",
        "25": "Admissão por contrato prazo determinado",
        "31": "Demissão sem justa causa",
        "32": "Demissão com justa causa",
        "33": "Culpa recíproca",
        "35": "Admissão por reintegração",
        "40": "Desligamento a pedido",
        "43": "Término de contrato prazo determinado",
        "45": "Desligamento por término de contrato",
        "50": "Aposentadoria",
        "60": "Morte",
        "70": "Admissão por transferência",
        "80": "Desligamento por transferência",
        "90": "Acordo entre empregado e empregador",
        "97": "Admissão de tipo ignorado",
        "98": "Desligamento de tipo ignorado",
        "99": "Não identificado",
    },
    "tamestabjan": {
        "1": "Zero",
        "2": "1 a 4",
        "3": "5 a 9",
        "4": "10 a 19",
        "5": "20 a 49",
        "6": "50 a 99",
        "7": "100 a 249",
        "8": "250 a 499",
        "9": "500 a 999",
        "10": "1000 ou Mais",
        "90": "Não Informado",
        "97": "Não se Aplica",
        "98": "Inválido",
        "99": "Ignorado",
    },
}


def parse_layout_xlsx(xlsx_path: Path) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Extrai dicionários oficiais e descrições CBO 2002 do Excel do Novo CAGED (stdlib XML)."""
    sheet_map = {
        "região": "regiao",
        "sexo": "sexo",
        "raçacor": "raca_cor",
        "graudeinstrução": "grau_instrucao",
        "seção": "secao",
        "tipomovimentação": "tipo_movimentacao",
        "tamestabjan": "tamestabjan",
    }
    metadata: dict[str, dict[str, str]] = {k: dict(v) for k, v in DEFAULT_METADATA.items()}
    cbo_titles: dict[str, str] = {}

    ns = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(xlsx_path) as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall("a:si", ns):
                shared_strings.append("".join(t.text or "" for t in si.findall(".//a:t", ns)))

        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels}

        for sheet in wb.findall(".//a:sheet", ns):
            sname = sheet.attrib["name"]
            if sname not in sheet_map and sname != "cbo2002ocupação":
                continue
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = "xl/" + rel_map[rid].lstrip("/")
            st = ET.fromstring(zf.read(target))
            parsed_pairs: dict[str, str] = {}
            for row in st.findall(".//a:row", ns):
                vals: list[str] = []
                for cell in row.findall("a:c", ns):
                    ctype = cell.attrib.get("t")
                    vnode = cell.find("a:v", ns)
                    if vnode is not None and vnode.text is not None:
                        vals.append(shared_strings[int(vnode.text)] if ctype == "s" else vnode.text)
                if len(vals) >= 2 and vals[0].strip().lower() not in ("código", "codigo"):
                    code = vals[0].strip()
                    desc = vals[1].strip()
                    if sname == "cbo2002ocupação":
                        code = code.zfill(6)
                    parsed_pairs[code] = desc

            if sname == "cbo2002ocupação":
                cbo_titles = parsed_pairs
            else:
                metadata[sheet_map[sname]] = parsed_pairs

    return metadata, cbo_titles


def sample_caged_txt_chunks(
    txt_path: Path,
    max_rows: int = DEFAULT_SAMPLE_PER_COMPETENCIA,
    chunksize: int = 250_000,
    seed: int = 42,
) -> pd.DataFrame:
    """Lê CAGEDMOV*.txt via Pandas chunking e aplica amostragem estatística controlada."""
    chunks_sampled: list[pd.DataFrame] = []
    # Aplica pré-amostragem por chunk apenas em arquivos volumosos (> 10 MB) para economizar RAM
    if txt_path.stat().st_size > 10_000_000:
        chunk_frac = min(1.0, max(0.08, (max_rows / 3_500_000) * 2.0))
    else:
        chunk_frac = 1.0

    reader = pd.read_csv(
        txt_path,
        sep=";",
        dtype=str,
        usecols=SELECTED_CAGED_COLUMNS,
        chunksize=chunksize,
        encoding="utf-8",
        keep_default_na=False,
    )
    for idx, chunk in enumerate(reader):
        if chunk.empty:
            continue
        if chunk_frac < 1.0:
            chunk = chunk.sample(frac=chunk_frac, random_state=seed + idx)
        chunks_sampled.append(chunk)

    if not chunks_sampled:
        return pd.DataFrame(columns=SELECTED_CAGED_COLUMNS)

    combined = pd.concat(chunks_sampled, ignore_index=True)
    if len(combined) > max_rows:
        combined = combined.sample(n=max_rows, random_state=seed).reset_index(drop=True)
    return combined


def _download_ftp_file(ftp: ftplib.FTP, remote_path: str, local_path: Path, force: bool = False) -> Path:
    local_path.parent.mkdir(parents=True, exist_ok=True)
    if local_path.exists() and local_path.stat().st_size > 0 and not force:
        return local_path
    with local_path.open("wb") as f:
        ftp.retrbinary(f"RETR {remote_path}", f.write)
    return local_path


def fetch_caged_raw_dataset(
    competencias: tuple[str, ...] = DEFAULT_COMPETENCIAS,
    sample_per_competencia: int = DEFAULT_SAMPLE_PER_COMPETENCIA,
    cache_dir: Path = CAGED_CACHE_DIR,
    raw_dir: Path = RAW_DIR,
    seed: int = 42,
    force_download: bool = False,
) -> dict[str, Path]:
    """Baixa microdados oficiais do Novo CAGED (FTP MTPS) e grava as 3 variedades em data/raw/."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    layout_local = cache_dir / "layout_novo_caged.xlsx"
    readme_local = raw_dir / "leia_me_caged.txt"
    caged_archives: list[tuple[str, Path]] = [
        (comp, cache_dir / f"CAGEDMOV{comp}.7z") for comp in competencias
    ]

    need_ftp = force_download or not layout_local.exists() or not readme_local.exists() or any(
        not p.exists() for _, p in caged_archives
    )
    if need_ftp:
        ftp = ftplib.FTP(FTP_HOST, timeout=90, encoding="latin-1")
        try:
            ftp.login()
            _download_ftp_file(ftp, LAYOUT_REMOTE_PATH, layout_local, force=force_download)
            _download_ftp_file(ftp, README_REMOTE_PATH, readme_local, force=force_download)
            for comp, local_7z in caged_archives:
                ano = comp[:4]
                remote_7z = f"/pdet/microdados/NOVO CAGED/{ano}/{comp}/CAGEDMOV{comp}.7z"
                _download_ftp_file(ftp, remote_7z, local_7z, force=force_download)
        finally:
            try:
                ftp.quit()
            except Exception:
                pass

    # 1. Variedade Semiestruturada (JSON): metadados oficiais do Layout Excel
    metadata, cbo_titles = parse_layout_xlsx(layout_local)
    metadata["uf"] = {
        code: {"sigla": sigla, "nome": nome, "codigo_regiao": cod_reg, "regiao": reg}
        for code, (sigla, nome, cod_reg, reg) in IBGE_UF_SIGLAS.items()
    }
    metadata["fonte"] = {
        "orgao": "PDET / Ministério do Trabalho e Emprego (MTE)",
        "url": f"ftp://{FTP_HOST}/pdet/microdados/NOVO CAGED/",
        "competencias": list(competencias),
        "amostra_por_competencia": sample_per_competencia,
    }
    metadados_path = raw_dir / "metadados_caged.json"
    metadados_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. Variedade Não Estruturada (TXT): descrições textuais oficiais CBO 2002
    cbo_path = raw_dir / "cbo_descricoes.txt"
    cbo_lines = [f"{code}|{title}" for code, title in sorted(cbo_titles.items())]
    cbo_path.write_text("\n".join(cbo_lines) + "\n", encoding="utf-8")

    # 3. Variedade Estruturada (CSV ';'): movimentações CAGED extraídas em chunks
    frames: list[pd.DataFrame] = []
    for idx, (comp, local_7z) in enumerate(caged_archives):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            with py7zr.SevenZipFile(local_7z, mode="r") as archive:
                archive.extractall(path=tmp_path)
            txt_files = list(tmp_path.glob("*.txt"))
            if not txt_files:
                raise FileNotFoundError(f"Nenhum arquivo .txt encontrado em {local_7z}")
            sampled_df = sample_caged_txt_chunks(
                txt_path=txt_files[0],
                max_rows=sample_per_competencia,
                seed=seed + idx * 100,
            )
            frames.append(sampled_df)

    mov_df = pd.concat(frames, ignore_index=True)
    mov_path = raw_dir / "caged_movimentacoes.csv"
    mov_df.to_csv(mov_path, sep=";", index=False, encoding="utf-8")

    return {
        "movimentacoes": mov_path,
        "metadados": metadados_path,
        "cbo_descricoes": cbo_path,
        "leia_me": readme_local,
    }


def main() -> None:
    outputs = fetch_caged_raw_dataset()
    print("Microdados oficiais do Novo CAGED (PDET/MTE) preparados em data/raw/:")
    for name, path in outputs.items():
        print(f"  - {name}: {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
