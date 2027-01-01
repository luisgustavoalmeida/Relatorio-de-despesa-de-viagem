from __future__ import annotations

import io
import shutil
from pathlib import Path

import img2pdf
from PIL import Image

from app.config import ROOT
from app.models.receipt import Receipt, ReceiptStatus
from app.models.trip import Trip
from app.ocr.categorizer import slugify_filename

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:
    pass


def _resolve_arquivo(arquivo: str) -> Path:
    p = Path(arquivo)
    if p.is_absolute():
        return p
    return (ROOT / p).resolve()


def _image_to_pdf_bytes(img: Image.Image) -> bytes:
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    elif img.mode == "L":
        img = img.convert("RGB")
    tmp = io.BytesIO()
    img.save(tmp, format="JPEG", quality=92)
    tmp.seek(0)
    return img2pdf.convert(tmp.read())


def _carregar_imagem_trabalho(path: Path, rotacao: int = 0) -> Image.Image:
    """Abre imagem (ou 1ª página de PDF) e aplica rotação da nota."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from app.ocr.pdfium_doc import documento_pdf

        with documento_pdf(path) as pdf:
            page = pdf[0]
            img = page.render(scale=2.0).to_pil()
    else:
        img = Image.open(path)
        img.load()
    if rotacao:
        img = img.rotate(-rotacao, expand=True)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    elif img.mode == "L":
        img = img.convert("RGB")
    return img.copy()


def caminho_para_comprovante(receipt: Receipt) -> Path:
    """Arquivo usado na saída: sempre a versão atual de trabalho.

    Após um recorte, ``receipt.arquivo`` é a imagem recortada.
    O backup em ``arquivo_pre_recorte`` (imagem completa) NUNCA é usado aqui.
    """
    path = _resolve_arquivo(receipt.arquivo)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    # Proteção: se por engano o caminho apontar para o backup, tenta achar a imagem atual
    if receipt.arquivo_pre_recorte:
        try:
            backup = _resolve_arquivo(receipt.arquivo_pre_recorte)
            if path.resolve() == backup.resolve():
                raise FileNotFoundError(
                    "Caminho da nota aponta para o backup pré-recorte; "
                    "use a imagem recortada em arquivo."
                )
        except FileNotFoundError:
            raise
        except Exception:
            pass

    return path


def receipt_to_pdf_bytes(receipt: Receipt) -> bytes:
    """Converte a versão atual da nota (páginas usadas, recorte e rotação) em PDF."""
    from app.ocr.paginas_nota import imagens_da_nota

    try:
        imagens = imagens_da_nota(receipt, scale=2.0, aplicar_rotacao=True)
    except Exception:
        path = caminho_para_comprovante(receipt)
        imagens = [_carregar_imagem_trabalho(path, receipt.rotacao)]

    if not imagens:
        raise ValueError("Nota sem páginas para exportar.")
    if len(imagens) == 1:
        return _image_to_pdf_bytes(imagens[0])

    jpeg_pages: list[bytes] = []
    for img in imagens:
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        tmp = io.BytesIO()
        img.save(tmp, format="JPEG", quality=92)
        jpeg_pages.append(tmp.getvalue())
    return img2pdf.convert(jpeg_pages)


def pdf_declaracao_sem_nota(receipt: Receipt, trip: Trip | None = None) -> bytes:
    """PDF de declaração quando o consumo não tem foto nem PDF da nota."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    largura, altura = A4
    y = altura - 64
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, "Declaração de consumo sem nota")
    y -= 28
    c.setFont("Helvetica", 10)
    linhas = [
        "Este consumo foi declarado sem comprovante fiscal anexado.",
        f"Motivo: {receipt.motivo_sem_nota_texto() or 'Não informado'}",
        f"Data: {receipt.data or '—'}" + (f"  {receipt.hora}" if receipt.hora else ""),
        f"Valor: {'' if receipt.valor is None else f'{receipt.valor:.2f}'.replace('.', ',')}",
        f"Estabelecimento: {receipt.estabelecimento or '—'}",
        f"Categoria: {receipt.categoria or 'Outros'}",
    ]
    if trip is not None:
        if trip.nome_funcionario:
            linhas.append(f"Funcionário: {trip.nome_funcionario}")
        projeto = " · ".join(p for p in (trip.contratante, trip.natureza_servico) if p)
        if projeto:
            linhas.append(f"Projeto: {projeto}")
    obs = (receipt.observacoes or "").strip()
    if obs:
        linhas.append(f"Observações: {obs}")
    for linha in linhas:
        texto = linha
        while texto:
            c.drawString(50, y, texto[:110])
            texto = texto[110:]
            y -= 16
            if y < 64:
                c.showPage()
                c.setFont("Helvetica", 10)
                y = altura - 64
        y -= 4
    c.save()
    return buf.getvalue()


def export_receipt_pdfs(trip: Trip, output_dir: Path, config: dict | None = None) -> Path:
    """Gera PDFs das notas em pastas com o nome da categoria.

    Usa sempre a imagem atual da nota (versão recortada quando o usuário recortou).
    Nome do arquivo: data_valor_estabelecimento.pdf
    """
    base = Path(output_dir)
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)

    ativos = [r for r in trip.receipts if r.status != ReceiptStatus.EXCLUIDA]
    ativos.sort(key=lambda r: (r.data_ordenacao(), r.estabelecimento or ""))

    for r in ativos:
        pasta = base / _nome_pasta_categoria(r.categoria)
        pasta.mkdir(parents=True, exist_ok=True)

        data_part = (r.data or "sem-data").replace("/", "-")
        if r.valor is not None:
            valor_part = f"{float(r.valor):.2f}".replace(".", "-")
        else:
            valor_part = "sem-valor"
        est = slugify_filename(r.estabelecimento or r.rotulo_arquivo(), max_len=50)
        base_nome = f"{data_part}_{valor_part}_{est}"
        if r.consumo_sem_nota():
            base_nome = f"{base_nome}_sem-nota"
        dest = pasta / f"{base_nome}.pdf"
        n = 1
        while dest.exists():
            dest = pasta / f"{base_nome}_{n}.pdf"
            n += 1

        try:
            if r.consumo_sem_nota():
                pdf_bytes = pdf_declaracao_sem_nota(r, trip)
            else:
                pdf_bytes = receipt_to_pdf_bytes(r)
            dest.write_bytes(pdf_bytes)
        except Exception as e:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas

            c = canvas.Canvas(str(dest), pagesize=A4)
            c.drawString(50, 800, f"Falha ao converter: {r.rotulo_arquivo()}")
            c.drawString(50, 780, str(e)[:100])
            c.save()

    return base


def _nome_pasta_categoria(categoria: str | None) -> str:
    """Nome de pasta legível a partir da categoria (seguro no Windows)."""
    nome = (categoria or "Outros").strip() or "Outros"
    nome = nome.replace("/", "-").replace("\\", "-")
    for ch in '<>:"|?*':
        nome = nome.replace(ch, "")
    nome = " ".join(nome.split())
    return nome[:100] or "Outros"
