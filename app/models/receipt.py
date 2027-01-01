from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class ReceiptStatus(str, Enum):
    PENDENTE = "pendente"
    CONFERIDA = "conferida"
    EXCLUIDA = "excluida"


MOTIVOS_SEM_NOTA: dict[str, str] = {
    "perdida": "Nota perdida",
    "nao_emitida": "Estabelecimento não emite nota",
    "outro": "Outro motivo",
}


@dataclass
class Receipt:
    """Nota/comprovante de despesa extraído de uma imagem ou PDF."""

    id: str
    arquivo: str
    valor: Optional[float] = None
    data: Optional[str] = None  # YYYY-MM-DD
    hora: str = ""  # HH:MM (emissão/compra)
    estabelecimento: str = ""
    cnpj: str = ""  # CNPJ formatado (consulta Receita / OCR)
    categoria: str = "Outros"
    moeda: str = "BRL"
    confianca: float = 0.0
    status: ReceiptStatus = ReceiptStatus.PENDENTE
    observacoes: str = ""
    rotacao: int = 0  # graus: 0, 90, 180, 270
    fonte_extracao: str = ""  # rapidocr | tesseract | visao | manual
    origem_pdf: str = ""  # PDF de origem, se a nota veio de separação
    pagina: Optional[int] = None
    parte: Optional[int] = None
    # Páginas 1-based usadas nesta nota. Vazio = todas as páginas do arquivo.
    paginas_usadas: list[int] = field(default_factory=list)
    # Rotação por página: {"1": 90, "2": 0}. Imagens usam também o campo rotacao.
    rotacao_paginas: dict[str, int] = field(default_factory=dict)
    # Recorte/trabalho por página de PDF: {"2": "projetos/.../p02.png"}
    arquivo_paginas: dict[str, str] = field(default_factory=dict)
    pre_recorte_paginas: dict[str, str] = field(default_factory=dict)
    arquivo_original: str = ""  # caminho antes de ir para excluidas/
    arquivo_pre_recorte: str = ""  # backup da imagem antes do 1º recorte
    # Fingerprint SHA-256 (data+hora+valor+comercio), não da imagem
    hash_conteudo: str = ""
    # Metadados da última conversa com IA (UI «Ver conversa»)
    ia_prompt: str = ""
    ia_resposta: str = ""
    ia_provedor: str = ""
    ia_modelo: str = ""
    ia_em: str = ""  # ISO da última extração com IA
    # Consumo declarado sem foto/PDF: nota perdida ou estabelecimento sem nota.
    sem_comprovante: bool = False
    motivo_sem_comprovante: str = ""
    atualizado_em: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def consumo_sem_nota(self) -> bool:
        return bool(self.sem_comprovante) or not str(self.arquivo or "").strip()

    def motivo_sem_nota_texto(self) -> str:
        chave = (self.motivo_sem_comprovante or "").strip()
        return MOTIVOS_SEM_NOTA.get(chave, chave)

    def rotulo_arquivo(self) -> str:
        if self.consumo_sem_nota():
            return "Sem nota"
        nome = Path(self.arquivo).name if self.arquivo else ""
        return nome or "—"

    def nome_exibicao(self) -> str:
        if (self.estabelecimento or "").strip():
            return self.estabelecimento.strip()
        if self.consumo_sem_nota():
            return "Consumo sem nota"
        return self.rotulo_arquivo()

    def data_ordenacao(self) -> date:
        if self.data:
            try:
                return date.fromisoformat(self.data)
            except ValueError:
                pass
        return date.max

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Receipt:
        status = data.get("status", ReceiptStatus.PENDENTE.value)
        if isinstance(status, ReceiptStatus):
            status_enum = status
        else:
            try:
                status_enum = ReceiptStatus(status)
            except ValueError:
                status_enum = ReceiptStatus.PENDENTE
        try:
            confianca = float(data.get("confianca", 0.0) or 0.0)
        except (TypeError, ValueError):
            confianca = 0.0
        try:
            rotacao = int(data.get("rotacao", 0) or 0)
        except (TypeError, ValueError):
            rotacao = 0

        paginas_usadas: list[int] = []
        bruto_pags = data.get("paginas_usadas") or []
        if isinstance(bruto_pags, (list, tuple)):
            for item in bruto_pags:
                try:
                    n = int(item)
                except (TypeError, ValueError):
                    continue
                if n >= 1 and n not in paginas_usadas:
                    paginas_usadas.append(n)

        def _mapa_int(chave: str) -> dict[str, int]:
            bruto = data.get(chave) or {}
            saida: dict[str, int] = {}
            if isinstance(bruto, dict):
                for k, v in bruto.items():
                    try:
                        saida[str(int(k))] = int(v) % 360
                    except (TypeError, ValueError):
                        continue
            return saida

        def _mapa_str(chave: str) -> dict[str, str]:
            bruto = data.get(chave) or {}
            saida: dict[str, str] = {}
            if isinstance(bruto, dict):
                for k, v in bruto.items():
                    if v:
                        try:
                            saida[str(int(k))] = str(v)
                        except (TypeError, ValueError):
                            continue
            return saida

        return cls(
            id=str(data.get("id") or ""),
            arquivo=str(data.get("arquivo") or ""),
            valor=data.get("valor"),
            data=data.get("data"),
            hora=data.get("hora", "") or "",
            estabelecimento=data.get("estabelecimento", ""),
            cnpj=data.get("cnpj", "") or "",
            categoria=data.get("categoria", "Outros"),
            moeda=data.get("moeda", "BRL"),
            confianca=confianca,
            status=status_enum,
            observacoes=data.get("observacoes", ""),
            rotacao=rotacao,
            fonte_extracao=data.get("fonte_extracao", ""),
            origem_pdf=data.get("origem_pdf", ""),
            pagina=data.get("pagina"),
            parte=data.get("parte"),
            paginas_usadas=paginas_usadas,
            rotacao_paginas=_mapa_int("rotacao_paginas"),
            arquivo_paginas=_mapa_str("arquivo_paginas"),
            pre_recorte_paginas=_mapa_str("pre_recorte_paginas"),
            arquivo_original=data.get("arquivo_original", ""),
            arquivo_pre_recorte=data.get("arquivo_pre_recorte", "") or "",
            hash_conteudo=data.get("hash_conteudo", "") or "",
            ia_prompt=data.get("ia_prompt", "") or "",
            ia_resposta=data.get("ia_resposta", "") or "",
            ia_provedor=data.get("ia_provedor", "") or "",
            ia_modelo=data.get("ia_modelo", "") or "",
            ia_em=data.get("ia_em", "") or "",
            sem_comprovante=bool(data.get("sem_comprovante")) or not str(data.get("arquivo") or "").strip(),
            motivo_sem_comprovante=str(data.get("motivo_sem_comprovante") or ""),
            atualizado_em=data.get("atualizado_em", datetime.now().isoformat(timespec="seconds")),
        )
