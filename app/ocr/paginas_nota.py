"""Páginas de uma nota: PDF com várias folhas continua sendo um comprovante."""

from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path
from typing import Iterable

from PIL import Image

from app.config import ROOT
from app.models.receipt import Receipt

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:
    pass

_COUNT_LOCK = threading.Lock()
_COUNT_CACHE: dict[tuple[str, int, int], int] = {}

_RENDER_LOCK = threading.Lock()
_RENDER_CACHE: OrderedDict[tuple, Image.Image] = OrderedDict()
_RENDER_CACHE_MAX = 12


def resolver_arquivo(arquivo: str) -> Path:
    p = Path(arquivo)
    if p.is_absolute():
        return p
    return (ROOT / p).resolve()


def _chave_arquivo(path: Path) -> tuple[str, int, int]:
    st = path.stat()
    return (str(path.resolve()), int(st.st_mtime_ns), int(st.st_size))


def eh_pdf(path: Path | str) -> bool:
    return Path(path).suffix.lower() == ".pdf"


def contar_paginas_pdf(path: Path) -> int:
    """Conta páginas sem renderizar (rápido e cacheado)."""
    path = Path(path)
    try:
        chave = _chave_arquivo(path)
    except OSError:
        return 0
    with _COUNT_LOCK:
        cached = _COUNT_CACHE.get(chave)
        if cached is not None:
            return cached
    from app.ocr.pdfium_doc import documento_pdf

    with documento_pdf(path) as pdf:
        n = int(len(pdf))
    with _COUNT_LOCK:
        _COUNT_CACHE[chave] = n
        if len(_COUNT_CACHE) > 256:
            # Descarta entradas antigas sem varrer o PDF de novo
            for old in list(_COUNT_CACHE.keys())[:64]:
                _COUNT_CACHE.pop(old, None)
    return n


def contar_paginas_arquivo(path: Path) -> int:
    path = Path(path)
    if not path.exists():
        return 0
    if eh_pdf(path):
        try:
            return max(1, contar_paginas_pdf(path))
        except Exception:
            return 1
    return 1


def paginas_efetivas(receipt: Receipt, total: int | None = None) -> list[int]:
    """Páginas 1-based usadas pela nota. Lista vazia no modelo = todas."""
    if total is None:
        try:
            total = contar_paginas_arquivo(resolver_arquivo(receipt.arquivo))
        except Exception:
            total = 1
    total = max(1, int(total or 1))
    escolhidas = []
    for p in receipt.paginas_usadas or []:
        try:
            n = int(p)
        except (TypeError, ValueError):
            continue
        if 1 <= n <= total and n not in escolhidas:
            escolhidas.append(n)
    if escolhidas:
        return escolhidas
    return list(range(1, total + 1))


def rotacao_da_pagina(receipt: Receipt, pagina: int) -> int:
    mapa = receipt.rotacao_paginas or {}
    bruto = mapa.get(str(pagina), mapa.get(pagina))  # type: ignore[arg-type]
    if bruto is None:
        bruto = receipt.rotacao or 0
    try:
        graus = int(bruto) % 360
    except (TypeError, ValueError):
        graus = 0
    if graus not in (0, 90, 180, 270):
        graus = (round(graus / 90) * 90) % 360
    return graus


def definir_rotacao_pagina(receipt: Receipt, pagina: int, graus: int) -> None:
    graus = int(graus) % 360
    if not receipt.rotacao_paginas:
        receipt.rotacao_paginas = {}
    receipt.rotacao_paginas[str(int(pagina))] = graus
    # Mantém rotacao global alinhada em notas de uma página / imagem
    if len(paginas_efetivas(receipt)) <= 1:
        receipt.rotacao = graus


def _aplicar_rotacao(img: Image.Image, graus: int) -> Image.Image:
    if not graus:
        return img
    return img.rotate(-graus, expand=True)


def _normalizar_rgb(img: Image.Image) -> Image.Image:
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    elif img.mode == "L":
        img = img.convert("RGB")
    return img


def _cache_get(chave: tuple) -> Image.Image | None:
    with _RENDER_LOCK:
        img = _RENDER_CACHE.get(chave)
        if img is None:
            return None
        _RENDER_CACHE.move_to_end(chave)
        return img.copy()


def _cache_put(chave: tuple, img: Image.Image) -> None:
    with _RENDER_LOCK:
        _RENDER_CACHE[chave] = img.copy()
        _RENDER_CACHE.move_to_end(chave)
        while len(_RENDER_CACHE) > _RENDER_CACHE_MAX:
            _RENDER_CACHE.popitem(last=False)


def invalidar_cache_render() -> None:
    with _RENDER_LOCK:
        _RENDER_CACHE.clear()


def render_pdf_pagina(path: Path, pagina: int, scale: float = 2.0) -> Image.Image:
    path = Path(path)
    chave_arq = _chave_arquivo(path)
    cache_key = ("pdf", chave_arq, int(pagina), round(float(scale), 3))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    from app.ocr.pdfium_doc import documento_pdf

    with documento_pdf(path) as pdf:
        total = len(pdf)
        idx = int(pagina) - 1
        if idx < 0 or idx >= total:
            raise IndexError(f"Página {pagina} fora do PDF ({total} página(s)).")
        pil = pdf[idx].render(scale=float(scale)).to_pil()
    pil = _normalizar_rgb(pil)
    _cache_put(cache_key, pil)
    return pil.copy()


def _abrir_imagem(path: Path) -> Image.Image:
    chave_arq = _chave_arquivo(path)
    cache_key = ("img", chave_arq)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    img = Image.open(path)
    img.load()
    img = _normalizar_rgb(img)
    _cache_put(cache_key, img)
    return img.copy()


def caminho_pagina_trabalho(receipt: Receipt, pagina: int) -> Path | None:
    mapa = receipt.arquivo_paginas or {}
    bruto = mapa.get(str(pagina)) or mapa.get(pagina)  # type: ignore[arg-type]
    if not bruto:
        return None
    path = resolver_arquivo(str(bruto))
    return path if path.exists() else None


def carregar_pagina_nota(
    receipt: Receipt,
    pagina: int,
    *,
    scale: float = 2.0,
    aplicar_rotacao: bool = True,
) -> Image.Image:
    """Abre a página de trabalho (recorte, se houver) já rotacionada."""
    trabalho = caminho_pagina_trabalho(receipt, pagina)
    if trabalho is not None:
        img = _abrir_imagem(trabalho)
    else:
        path = resolver_arquivo(receipt.arquivo)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {path}")
        if eh_pdf(path):
            img = render_pdf_pagina(path, pagina, scale=scale)
        else:
            img = _abrir_imagem(path)
    if aplicar_rotacao:
        img = _aplicar_rotacao(img, rotacao_da_pagina(receipt, pagina))
    return img


def imagens_da_nota(
    receipt: Receipt,
    *,
    scale: float = 2.0,
    aplicar_rotacao: bool = True,
    max_side: int | None = None,
) -> list[Image.Image]:
    path = resolver_arquivo(receipt.arquivo)
    total = contar_paginas_arquivo(path) if path.exists() else 1
    paginas = paginas_efetivas(receipt, total)
    imagens: list[Image.Image] = []
    for pagina in paginas:
        img = carregar_pagina_nota(
            receipt, pagina, scale=scale, aplicar_rotacao=aplicar_rotacao
        )
        if max_side:
            w, h = img.size
            fator = min(1.0, float(max_side) / max(w, h, 1))
            if fator < 1.0:
                img = img.resize(
                    (max(1, int(w * fator)), max(1, int(h * fator))),
                    Image.Resampling.LANCZOS,
                )
        imagens.append(img)
    return imagens


def empilhar_imagens(
    imagens: Iterable[Image.Image],
    *,
    max_largura: int = 1600,
    max_altura: int = 4200,
    gap: int = 16,
) -> Image.Image:
    """Empilha páginas na vertical para a IA ler o comprovante inteiro numa imagem."""
    lista = [_normalizar_rgb(im) for im in imagens]
    if not lista:
        raise ValueError("Nenhuma página para empilhar.")
    if len(lista) == 1:
        img = lista[0]
        w, h = img.size
        fator = min(1.0, max_largura / max(w, 1), max_altura / max(h, 1))
        if fator < 1.0:
            img = img.resize(
                (max(1, int(w * fator)), max(1, int(h * fator))),
                Image.Resampling.LANCZOS,
            )
        return img

    ajustadas: list[Image.Image] = []
    for im in lista:
        w, h = im.size
        if w > max_largura:
            nh = max(1, int(h * (max_largura / w)))
            im = im.resize((max_largura, nh), Image.Resampling.LANCZOS)
        ajustadas.append(im)

    largura = max(im.size[0] for im in ajustadas)
    altura = sum(im.size[1] for im in ajustadas) + gap * (len(ajustadas) - 1)
    canvas = Image.new("RGB", (largura, altura), (255, 255, 255))
    y = 0
    for im in ajustadas:
        x = (largura - im.size[0]) // 2
        canvas.paste(im, (x, y))
        y += im.size[1] + gap

    w, h = canvas.size
    fator = min(1.0, max_largura / max(w, 1), max_altura / max(h, 1))
    if fator < 1.0:
        canvas = canvas.resize(
            (max(1, int(w * fator)), max(1, int(h * fator))),
            Image.Resampling.LANCZOS,
        )
    return canvas


def jpeg_bytes_da_nota(receipt: Receipt, *, max_side: int = 1600) -> bytes:
    import io

    imagens = imagens_da_nota(receipt, scale=2.0, aplicar_rotacao=True, max_side=max_side)
    img = empilhar_imagens(imagens, max_largura=max_side)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def rotulo_paginas(receipt: Receipt) -> str:
    if not str(receipt.arquivo or "").strip():
        return ""
    try:
        path = resolver_arquivo(receipt.arquivo)
    except Exception:
        return ""
    if not path.exists():
        return ""
    total = contar_paginas_arquivo(path)
    usadas = paginas_efetivas(receipt, total)
    if total <= 1 and not receipt.paginas_usadas:
        return ""
    if usadas == list(range(1, total + 1)):
        return f"{total} págs."
    if len(usadas) == 1:
        return f"pág. {usadas[0]}/{total}"
    return f"págs. {','.join(str(p) for p in usadas)}/{total}"
