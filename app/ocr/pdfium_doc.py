"""Abertura serializada de PDF. O PDFium não é seguro entre threads."""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PDFIUM_LOCK = threading.RLock()


@contextmanager
def documento_pdf(path: Path | str) -> Iterator[object]:
    """Abre o PDF com exclusividade e fecha ao sair.

    A leitura em paralelo (várias notas ao mesmo tempo, ou a prévia junto
    com a extração) faz o PDFium recusar arquivos válidos.
    """
    import pypdfium2 as pdfium

    caminho = str(Path(path))
    with PDFIUM_LOCK:
        ultimo: Exception | None = None
        pdf = None
        for tentativa in range(3):
            try:
                pdf = pdfium.PdfDocument(caminho)
                ultimo = None
                break
            except Exception as exc:
                ultimo = exc
                time.sleep(0.05 * (tentativa + 1))
        if pdf is None:
            assert ultimo is not None
            raise ultimo
        try:
            yield pdf
        finally:
            pdf.close()
