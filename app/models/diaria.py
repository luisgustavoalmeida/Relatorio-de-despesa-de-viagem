"""Diárias de alimentação: valores coloridos e dias marcados no calendário."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable

CORES_DIARIA: tuple[str, ...] = (
    "#1a73e8",
    "#188038",
    "#e37400",
    "#9334e6",
    "#d93025",
    "#00897b",
    "#c2185b",
    "#5d4037",
)

NOMES_PADRAO: tuple[str, ...] = ("Vai à obra", "Não vai à obra")


def novo_id() -> str:
    return uuid.uuid4().hex[:10]


def parse_data_usuario(texto: str | None) -> date | None:
    """Aceita AAAA-MM-DD ou DD/MM/AAAA."""
    bruto = (texto or "").strip()
    if not bruto:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(bruto[:10], fmt).date()
        except ValueError:
            continue
    return None


def formatar_data_br(valor: date | str | None) -> str:
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    d = parse_data_usuario(str(valor) if valor else None)
    return d.strftime("%d/%m/%Y") if d else ""


def dias_do_periodo(inicio: date, fim: date) -> list[date]:
    if fim < inicio:
        return []
    out: list[date] = []
    atual = inicio
    while atual <= fim:
        out.append(atual)
        atual += timedelta(days=1)
    return out


def normalizar_cor(cor: str | None) -> str:
    texto = str(cor or "").strip().lower()
    if len(texto) == 7 and texto.startswith("#"):
        try:
            int(texto[1:], 16)
            return texto
        except ValueError:
            return ""
    return ""


def cor_por_indice(indice: int) -> str:
    return CORES_DIARIA[indice % len(CORES_DIARIA)]


def proxima_cor_livre(usadas: Iterable[str]) -> str:
    """Primeira cor da paleta ainda livre; se todas estiverem em uso, gera outra distinta."""
    ocupadas = {normalizar_cor(c) for c in usadas if normalizar_cor(c)}
    for cor in CORES_DIARIA:
        if cor.lower() not in ocupadas:
            return cor
    passo = 0
    while True:
        # Tons afastados para continuar distinguindo as legendas.
        matiz = (passo * 47) % 360
        cor = _hsv_para_hex(matiz, 0.62, 0.78)
        if cor not in ocupadas:
            return cor
        passo += 1
        if passo > 720:
            return "#607d8b"


def _hsv_para_hex(h: float, s: float, v: float) -> str:
    c = v * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = v - c
    if h < 60:
        r, g, b = c, x, 0.0
    elif h < 120:
        r, g, b = x, c, 0.0
    elif h < 180:
        r, g, b = 0.0, c, x
    elif h < 240:
        r, g, b = 0.0, x, c
    elif h < 300:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    return "#{:02x}{:02x}{:02x}".format(int((r + m) * 255), int((g + m) * 255), int((b + m) * 255))


def garantir_cores_unicas(valores: list) -> bool:
    """Troca cores repetidas. Devolve True se algum valor mudou."""
    usadas: set[str] = set()
    mudou = False
    for item in valores:
        cor = normalizar_cor(getattr(item, "cor", ""))
        if not cor or cor in usadas:
            cor = proxima_cor_livre(usadas)
            item.cor = cor
            mudou = True
        elif cor != getattr(item, "cor", ""):
            item.cor = cor
            mudou = True
        usadas.add(cor)
    return mudou


@dataclass
class ValorDiaria:
    id: str
    nome: str
    valor: float | None
    cor: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nome": self.nome,
            "valor": self.valor,
            "cor": self.cor,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], indice: int = 0) -> ValorDiaria:
        raw = data or {}
        valor = raw.get("valor")
        if valor is None or valor == "":
            numero = None
        else:
            try:
                numero = float(valor)
            except (TypeError, ValueError):
                numero = None
        cor = str(raw.get("cor") or "").strip() or cor_por_indice(indice)
        return cls(
            id=str(raw.get("id") or novo_id()),
            nome=str(raw.get("nome") or "").strip() or f"Valor {indice + 1}",
            valor=numero,
            cor=cor,
        )


@dataclass
class DiaDiaria:
    data: str  # YYYY-MM-DD
    valor_id: str

    def to_dict(self) -> dict[str, Any]:
        return {"data": self.data, "valor_id": self.valor_id}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DiaDiaria | None:
        raw = data or {}
        d = parse_data_usuario(str(raw.get("data") or ""))
        valor_id = str(raw.get("valor_id") or "").strip()
        if not d or not valor_id:
            return None
        return cls(data=d.isoformat(), valor_id=valor_id)


def valores_sugeridos() -> list[ValorDiaria]:
    return [
        ValorDiaria(id=novo_id(), nome=nome, valor=None, cor=cor_por_indice(i))
        for i, nome in enumerate(NOMES_PADRAO)
    ]


def mapa_valores(valores: Iterable[ValorDiaria]) -> dict[str, ValorDiaria]:
    return {v.id: v for v in valores if v.id}
