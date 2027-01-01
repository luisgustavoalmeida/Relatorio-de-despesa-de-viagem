from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path

from app.config import ROOT, load_config, resolve_path
from app.models.receipt import Receipt, ReceiptStatus
from app.models.trip import Trip
from app.ocr.paginas_nota import contar_paginas_arquivo, eh_pdf


def save_trip(trip: Trip) -> Path:
    """Persiste o projeto na pasta do projeto (projetos/<slug>/projeto.json)."""
    if not trip.pasta_raiz:
        raise ValueError("Projeto sem pasta_raiz — crie ou abra um projeto antes de salvar.")
    trip.atualizado_em = datetime.now().isoformat(timespec="seconds")
    from app.projects import salvar_projeto

    return salvar_projeto(trip)


def _to_rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())


_SKIP_DIRS_NOTAS = {"excluidas", "_pre_recorte", "_trabalho"}


def _walk_files(pasta: Path, skip_dirs: set[str]) -> list[Path]:
    """Lista ficheiros sem descer a pastas internas irrelevantes."""
    if not pasta.exists():
        return []
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(pasta):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
        for name in filenames:
            if name.startswith("."):
                continue
            files.append(Path(dirpath) / name)
    files.sort()
    return files


def list_receipt_files(pasta_notas: str | Path, config: dict | None = None) -> list[Path]:
    """Lista imagens elegíveis (incluindo separadas de PDF). Ignora pasta excluidas/."""
    cfg = config or load_config()
    pasta = resolve_path(str(pasta_notas))
    if not pasta.exists():
        pasta.mkdir(parents=True, exist_ok=True)
        return []

    img_exts = {e.lower() for e in cfg.get("extensoes_imagem", [])}
    files: list[Path] = []
    for p in _walk_files(pasta, _SKIP_DIRS_NOTAS):
        if p.suffix.lower() in img_exts:
            files.append(p)
    return files


def excluded_dir(config: dict | None = None, pasta_notas: str | Path | None = None) -> Path:
    cfg = config or load_config()
    if pasta_notas:
        return resolve_path(str(pasta_notas)) / "excluidas"
    rel = cfg.get("pastas", {}).get("excluidas")
    if rel:
        return resolve_path(rel)
    base = resolve_path(cfg["pastas"]["notas"])
    return base / "excluidas"


def _unique_dest(dest_dir: Path, filename: str) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    if not dest.exists():
        return dest
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    n = 1
    while n < 10_000:
        candidate = dest_dir / f"{stem}_{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1
    raise OSError(f"Não foi possível criar um nome único em {dest_dir}")


def _resolve_arquivo(arquivo: str) -> Path:
    p = Path(arquivo)
    if p.is_absolute():
        return p
    return (ROOT / p).resolve()


def arquivo_compartilhado(trip: Trip, receipt: Receipt) -> bool:
    """True se outra nota ainda aponta para o mesmo arquivo (PDF dividido)."""
    if not receipt.arquivo:
        return False
    try:
        alvo = _resolve_arquivo(receipt.arquivo)
    except Exception:
        return False
    for outro in trip.receipts:
        if outro.id == receipt.id or not outro.arquivo:
            continue
        try:
            if _resolve_arquivo(outro.arquivo) == alvo:
                return True
        except Exception:
            continue
        if outro.origem_pdf:
            try:
                if _resolve_arquivo(outro.origem_pdf) == alvo:
                    return True
            except Exception:
                continue
    return False


def move_receipt_to_excluded(
    receipt: Receipt,
    config: dict | None = None,
    pasta_notas: str | Path | None = None,
    *,
    trip: Trip | None = None,
) -> Path:
    """Move o arquivo da nota para a pasta excluidas/ e atualiza o receipt.

    PDFs (e arquivos partilhados por várias notas) ficam no sítio: só o estado muda.
    """
    import shutil

    cfg = config or load_config()
    if receipt.consumo_sem_nota():
        receipt.status = ReceiptStatus.EXCLUIDA
        receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
        return Path()

    src = _resolve_arquivo(receipt.arquivo)
    dest_dir = excluded_dir(cfg, pasta_notas=pasta_notas)

    if not receipt.arquivo_original:
        receipt.arquivo_original = receipt.arquivo

    compartilhado = bool(trip and arquivo_compartilhado(trip, receipt))
    pdf = src.suffix.lower() == ".pdf" or (receipt.arquivo or "").lower().endswith(".pdf")

    if not src.exists():
        # Arquivo já sumiu; só marca como excluída mantendo caminho
        receipt.status = ReceiptStatus.EXCLUIDA
        receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
        return src

    # Já está na pasta de excluídas?
    try:
        if "excluidas" in src.parts:
            receipt.status = ReceiptStatus.EXCLUIDA
            receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
            return src
    except Exception:
        pass

    if pdf or compartilhado:
        receipt.status = ReceiptStatus.EXCLUIDA
        receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
        return src

    dest = _unique_dest(dest_dir, src.name)
    shutil.move(str(src), str(dest))
    receipt.arquivo = _to_rel(dest)
    receipt.status = ReceiptStatus.EXCLUIDA
    receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
    return dest


def restore_receipt_from_excluded(
    receipt: Receipt,
    config: dict | None = None,
    pasta_notas: str | Path | None = None,
) -> Path:
    """Restaura o arquivo da pasta excluidas/ para o local original (ou notas/)."""
    import shutil

    cfg = config or load_config()
    if receipt.consumo_sem_nota():
        receipt.status = ReceiptStatus.PENDENTE
        receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
        return Path()

    src = _resolve_arquivo(receipt.arquivo)

    if receipt.arquivo_original:
        dest = _resolve_arquivo(receipt.arquivo_original)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.resolve() != src.resolve():
            dest = _unique_dest(dest.parent, dest.name)
    else:
        base_notas = resolve_path(str(pasta_notas or cfg["pastas"]["notas"]))
        dest = _unique_dest(base_notas, src.name)

    # PDF / arquivo que não foi movido: só reativa a nota
    if src.exists() and receipt.arquivo_original:
        try:
            original = _resolve_arquivo(receipt.arquivo_original)
            if src.resolve() == original.resolve() or src.suffix.lower() == ".pdf":
                receipt.arquivo = receipt.arquivo_original or receipt.arquivo
                receipt.arquivo_original = ""
                receipt.status = ReceiptStatus.PENDENTE
                receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
                return _resolve_arquivo(receipt.arquivo)
        except Exception:
            pass

    if src.exists() and src.resolve() != dest.resolve():
        shutil.move(str(src), str(dest))
        receipt.arquivo = _to_rel(dest)
    elif dest.exists():
        receipt.arquivo = _to_rel(dest)

    receipt.arquivo_original = ""
    receipt.status = ReceiptStatus.PENDENTE
    receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")
    return _resolve_arquivo(receipt.arquivo)


def list_source_pdfs(pasta_notas: str | Path, config: dict | None = None) -> list[Path]:
    """Lista PDFs de origem na pasta de notas (ignora pasta _separados)."""
    cfg = config or load_config()
    pasta = resolve_path(str(pasta_notas))
    if not pasta.exists():
        return []
    pdf_exts = {e.lower() for e in cfg.get("extensoes_pdf", [".pdf"])}
    pdfs: list[Path] = []
    for p in _walk_files(pasta, _SKIP_DIRS_NOTAS | {"_separados"}):
        if p.suffix.lower() in pdf_exts:
            pdfs.append(p)
    return pdfs


def separated_dir_for(pdf_path: Path, pasta_notas: Path) -> Path:
    return pasta_notas / "_separados" / pdf_path.stem


def _pdf_ja_no_projeto(trip: Trip, pdf_res: Path) -> bool:
    """True se o PDF já gerou nota (inteira ou páginas de projetos antigos)."""
    for r in trip.receipts:
        if r.arquivo:
            try:
                if _resolve_arquivo(r.arquivo) == pdf_res:
                    return True
            except Exception:
                pass
        if r.origem_pdf:
            try:
                if _resolve_arquivo(r.origem_pdf) == pdf_res:
                    return True
            except Exception:
                pass
    return False


def process_pdfs_in_folder(trip: Trip, config: dict | None = None) -> tuple[list[Receipt], int]:
    """Registra cada PDF como UMA nota. A divisão fica a cargo do usuário."""
    cfg = config or load_config()
    pasta = resolve_path(trip.pasta_notas)

    novos: list[Receipt] = []
    pdfs_processados = 0

    for pdf in list_source_pdfs(pasta, cfg):
        pdf_res = pdf.resolve()
        if _pdf_ja_no_projeto(trip, pdf_res):
            continue

        receipt = Receipt(
            id=str(uuid.uuid4()),
            arquivo=_to_rel(pdf_res),
            categoria="Outros",
            moeda=cfg.get("moeda", "BRL"),
            status=ReceiptStatus.PENDENTE,
            origem_pdf=_to_rel(pdf_res),
        )
        trip.receipts.append(receipt)
        novos.append(receipt)
        pdfs_processados += 1

    return novos, pdfs_processados


def aplicar_paginas_usadas(receipt: Receipt, paginas: list[int], total: int | None = None) -> None:
    """Define as páginas da nota. Lista completa (ou vazia) volta ao padrão «todas»."""
    if total is None:
        try:
            total = contar_paginas_arquivo(_resolve_arquivo(receipt.arquivo))
        except Exception:
            total = 1
    limpas: list[int] = []
    for p in paginas:
        try:
            n = int(p)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= max(1, total) and n not in limpas:
            limpas.append(n)
    if not limpas:
        raise ValueError("A nota precisa de pelo menos uma página.")
    if limpas == list(range(1, max(1, total) + 1)):
        receipt.paginas_usadas = []
    else:
        receipt.paginas_usadas = limpas
    receipt.pagina = limpas[0] if len(limpas) == 1 else None
    receipt.atualizado_em = datetime.now().isoformat(timespec="seconds")


def _novo_receipt_pdf(
    trip: Trip,
    pdf_res: Path,
    paginas: list[int],
    cfg: dict,
    *,
    origem: Receipt | None = None,
) -> Receipt:
    receipt = Receipt(
        id=str(uuid.uuid4()),
        arquivo=_to_rel(pdf_res),
        categoria=(origem.categoria if origem else "Outros") or "Outros",
        moeda=cfg.get("moeda", "BRL"),
        status=ReceiptStatus.PENDENTE,
        origem_pdf=_to_rel(pdf_res),
        observacoes=(origem.observacoes if origem else "") or "",
    )
    aplicar_paginas_usadas(receipt, paginas)
    trip.receipts.append(receipt)
    return receipt


def dividir_nota_pdf(
    trip: Trip,
    receipt: Receipt,
    grupos: list[list[int]],
    config: dict | None = None,
) -> list[Receipt]:
    """Divide uma nota-PDF em várias, cada grupo de páginas vira uma nota."""
    cfg = config or load_config()
    path = _resolve_arquivo(receipt.arquivo)
    if not eh_pdf(path) and not (receipt.origem_pdf and eh_pdf(_resolve_arquivo(receipt.origem_pdf))):
        raise ValueError("Só é possível dividir um PDF.")
    pdf_res = path if eh_pdf(path) else _resolve_arquivo(receipt.origem_pdf)
    total = contar_paginas_arquivo(pdf_res)

    grupos_ok: list[list[int]] = []
    vistos: set[int] = set()
    for grupo in grupos:
        limpo: list[int] = []
        for p in grupo:
            n = int(p)
            if 1 <= n <= total and n not in vistos:
                limpo.append(n)
                vistos.add(n)
        if limpo:
            grupos_ok.append(limpo)
    if len(grupos_ok) < 2:
        raise ValueError("Para dividir, forme pelo menos duas notas com páginas.")

    # A nota atual fica com o primeiro grupo
    aplicar_paginas_usadas(receipt, grupos_ok[0], total)
    receipt.arquivo = _to_rel(pdf_res)
    receipt.origem_pdf = _to_rel(pdf_res)
    receipt.fonte_extracao = ""
    receipt.valor = None
    receipt.data = None
    receipt.hora = ""
    receipt.hash_conteudo = ""
    receipt.status = ReceiptStatus.PENDENTE

    criadas = [receipt]
    for grupo in grupos_ok[1:]:
        criadas.append(_novo_receipt_pdf(trip, pdf_res, grupo, cfg, origem=receipt))
    return criadas


def extrair_pagina_como_nota(
    trip: Trip,
    receipt: Receipt,
    pagina: int,
    config: dict | None = None,
) -> Receipt:
    """Tira uma página da nota atual e cria outra nota só com ela."""
    cfg = config or load_config()
    path = _resolve_arquivo(receipt.arquivo)
    pdf_res = path if eh_pdf(path) else _resolve_arquivo(receipt.origem_pdf or receipt.arquivo)
    if not eh_pdf(pdf_res):
        raise ValueError("Esta nota não é um PDF.")
    total = contar_paginas_arquivo(pdf_res)
    usadas = list(receipt.paginas_usadas) or list(range(1, total + 1))
    pagina = int(pagina)
    if pagina not in usadas:
        raise ValueError(f"A página {pagina} não faz parte desta nota.")
    if len(usadas) <= 1:
        raise ValueError("A nota só tem uma página; não há o que separar.")
    restantes = [p for p in usadas if p != pagina]
    aplicar_paginas_usadas(receipt, restantes, total)
    receipt.fonte_extracao = ""
    receipt.status = ReceiptStatus.PENDENTE
    return _novo_receipt_pdf(trip, pdf_res, [pagina], cfg, origem=receipt)


def irmaos_do_mesmo_pdf(trip: Trip, receipt: Receipt) -> list[Receipt]:
    origem = receipt.origem_pdf or (receipt.arquivo if eh_pdf(receipt.arquivo) else "")
    if not origem:
        return [receipt]
    try:
        alvo = _resolve_arquivo(origem)
    except Exception:
        return [receipt]
    grupo: list[Receipt] = []
    for r in trip.receipts:
        cand = r.origem_pdf or (r.arquivo if r.arquivo and eh_pdf(r.arquivo) else "")
        if not cand:
            continue
        try:
            if _resolve_arquivo(cand) == alvo:
                grupo.append(r)
        except Exception:
            continue
    return grupo or [receipt]


def reunir_notas_do_pdf(trip: Trip, receipt: Receipt) -> Receipt:
    """Junta de novo as notas geradas do mesmo PDF numa só, com todas as páginas."""
    grupo = [r for r in irmaos_do_mesmo_pdf(trip, receipt) if r.status != ReceiptStatus.EXCLUIDA]
    if len(grupo) < 2:
        raise ValueError("Não há outras notas deste PDF para reunir.")
    origem = receipt.origem_pdf or receipt.arquivo
    pdf_res = _resolve_arquivo(origem)
    if not pdf_res.exists() or not eh_pdf(pdf_res):
        raise ValueError("O PDF original não foi encontrado.")

    principal = receipt if receipt in grupo else grupo[0]
    principal.arquivo = _to_rel(pdf_res)
    principal.origem_pdf = _to_rel(pdf_res)
    principal.paginas_usadas = []
    principal.pagina = None
    principal.parte = None
    principal.arquivo_paginas = {}
    principal.fonte_extracao = ""
    principal.valor = None
    principal.data = None
    principal.hora = ""
    principal.hash_conteudo = ""
    principal.status = ReceiptStatus.PENDENTE
    principal.observacoes = ""
    principal.atualizado_em = datetime.now().isoformat(timespec="seconds")

    for outro in grupo:
        if outro.id == principal.id:
            continue
        outro.status = ReceiptStatus.EXCLUIDA
        outro.atualizado_em = datetime.now().isoformat(timespec="seconds")
    return principal


def _dedupe_receipts_by_arquivo(trip: Trip) -> int:
    """Remove receipts duplicados do mesmo arquivo (mantém o mais completo)."""
    melhores: dict[Path, Receipt] = {}
    ordem: list[Receipt] = []
    removidos = 0

    def _score(r: Receipt) -> tuple:
        return (
            1 if (r.fonte_extracao and r.fonte_extracao != "falha") else 0,
            1 if r.valor is not None else 0,
            1 if r.data else 0,
            1 if r.hora else 0,
            float(r.confianca or 0),
            1 if r.status == ReceiptStatus.CONFERIDA else 0,
        )

    for r in trip.receipts:
        if not r.arquivo:
            ordem.append(r)
            continue
        try:
            key = _resolve_arquivo(r.arquivo)
        except Exception:
            ordem.append(r)
            continue
        prev = melhores.get(key)
        if prev is None:
            melhores[key] = r
            ordem.append(r)
            continue
        if _score(r) > _score(prev):
            # substitui o anterior na ordem
            try:
                idx = ordem.index(prev)
                ordem[idx] = r
            except ValueError:
                ordem.append(r)
            melhores[key] = r
        removidos += 1

    if removidos:
        # Reconstrói lista preservando ordem, sem duplicatas de path
        vistos: set[Path] = set()
        limpos: list[Receipt] = []
        for r in ordem:
            if not r.arquivo:
                limpos.append(r)
                continue
            try:
                key = _resolve_arquivo(r.arquivo)
            except Exception:
                limpos.append(r)
                continue
            if key in vistos:
                continue
            # garante o melhor para este path
            limpos.append(melhores.get(key, r))
            vistos.add(key)
        trip.receipts = limpos
    return removidos


def sync_receipts_from_folder(trip: Trip, config: dict | None = None) -> tuple[list[Receipt], list[str]]:
    """Registra PDFs (uma nota por arquivo) e adiciona novas imagens da pasta."""
    cfg = config or load_config()

    _dedupe_receipts_by_arquivo(trip)

    novos_pdf, _ = process_pdfs_in_folder(trip, cfg)

    files = list_receipt_files(trip.pasta_notas, cfg)
    # Sempre resolver via ROOT — Path(arquivo).resolve() usa o CWD e
    # pode falhar, re-cadastrando notas antigas como se fossem novas.
    existentes = {_resolve_arquivo(r.arquivo) for r in trip.receipts if r.arquivo}
    novos: list[Receipt] = list(novos_pdf)

    for f in files:
        resolved = f.resolve()
        if resolved in existentes:
            continue
        # Imagens geradas de PDF já entram via process_pdfs; se sobrar alguma solta, adiciona
        receipt = Receipt(
            id=str(uuid.uuid4()),
            arquivo=_to_rel(resolved),
            categoria="Outros",
            moeda=cfg.get("moeda", "BRL"),
            status=ReceiptStatus.PENDENTE,
        )
        # Se está dentro de _separados, tenta ligar ao PDF
        if "_separados" in resolved.parts:
            try:
                # .../notas/_separados/<stem>/arquivo.png
                stem_dir = resolved.parent
                pdf_candidato = resolve_path(trip.pasta_notas) / f"{stem_dir.name}.pdf"
                if pdf_candidato.exists():
                    receipt.origem_pdf = _to_rel(pdf_candidato)
            except Exception:
                pass

        trip.receipts.append(receipt)
        novos.append(receipt)
        existentes.add(resolved)

    return novos, [r.arquivo for r in novos]


def format_brl(valor: float | None) -> str:
    if valor is None:
        return "—"
    s = f"{valor:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")
