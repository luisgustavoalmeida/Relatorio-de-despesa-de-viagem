"""Diálogo simples para escolher páginas da nota ou dividir um PDF."""

from __future__ import annotations

from tkinter import messagebox
from typing import Callable

import customtkinter as ctk
from PIL import Image

from app.gui.tema import (
    COR_FUNDO_CARD,
    COR_FUNDO_SECUNDARIO,
    COR_PRIMARIA,
    COR_SUCESSO,
    COR_TEXTO,
    COR_TEXTO_SECUNDARIO,
    FONT_DICA,
    FONT_INTERFACE,
    FONT_TITULO,
)
from app.models.receipt import Receipt
from app.ocr.paginas_nota import (
    carregar_pagina_nota,
    contar_paginas_arquivo,
    paginas_efetivas,
    resolver_arquivo,
    rotacao_da_pagina,
)


class PdfPaginasDialog(ctk.CTkToplevel):
    """Miniaturas do PDF: manter páginas, remover, ou agrupar em várias notas."""

    def __init__(
        self,
        master,
        receipt: Receipt,
        *,
        modo: str = "paginas",
        on_aplicar_paginas: Callable[[list[int]], None] | None = None,
        on_dividir: Callable[[list[list[int]]], None] | None = None,
        on_extrair_pagina: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.receipt = receipt
        self.modo = modo if modo in {"paginas", "dividir"} else "paginas"
        self.on_aplicar_paginas = on_aplicar_paginas
        self.on_dividir = on_dividir
        self.on_extrair_pagina = on_extrair_pagina

        self.title("Dividir PDF em notas" if self.modo == "dividir" else "Páginas desta nota")
        self.geometry("860x620")
        self.minsize(720, 520)
        self.transient(master)
        self.grab_set()
        from app.gui.janela import agendar_encaixe_dialogo

        agendar_encaixe_dialogo(self)

        path = resolver_arquivo(receipt.arquivo)
        self._total = contar_paginas_arquivo(path)
        self._usadas = set(paginas_efetivas(receipt, self._total))
        self._grupo: dict[int, int] = {p: 1 for p in range(1, self._total + 1)}
        self._selecionada = min(self._usadas) if self._usadas else 1
        self._thumbs: dict[int, ctk.CTkImage] = {}
        self._cards: dict[int, ctk.CTkFrame] = {}

        self._build()
        self.after(40, self._carregar_miniaturas)
        self.after(60, self.focus_force)

    def _build(self) -> None:
        ctk.CTkLabel(
            self,
            text="Dividir PDF em várias notas" if self.modo == "dividir" else "Páginas desta nota",
            font=FONT_TITULO,
        ).pack(anchor="w", padx=16, pady=(16, 4))

        if self.modo == "dividir":
            dica = (
                "Cada grupo vira uma nota. Recibos com várias páginas (Uber, hotel, etc.) "
                "devem ficar no mesmo grupo. Use «Uma nota por página» só quando o PDF "
                "tiver comprovantes diferentes."
            )
        else:
            dica = (
                "Por padrão todas as páginas pertencem a esta nota. Desmarque o que não "
                "deve entrar (folha em branco, verso, propaganda). A página marcada em azul "
                "é a selecionada para as ações abaixo."
            )
        ctk.CTkLabel(
            self,
            text=dica,
            wraplength=820,
            justify="left",
            font=FONT_DICA,
            text_color=COR_TEXTO_SECUNDARIO,
        ).pack(anchor="w", padx=16, pady=(0, 8))

        atalhos = ctk.CTkFrame(self, fg_color="transparent")
        atalhos.pack(fill="x", padx=16, pady=(0, 8))
        if self.modo == "dividir":
            ctk.CTkButton(
                atalhos, text="Tudo numa nota", width=140, command=self._tudo_junto
            ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                atalhos, text="Uma nota por página", width=170, command=self._uma_por_pagina
            ).pack(side="left", padx=6)
        else:
            ctk.CTkButton(
                atalhos, text="Usar todas", width=110, command=self._usar_todas
            ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                atalhos,
                text="Usar só a selecionada",
                width=170,
                command=self._usar_so_selecionada,
            ).pack(side="left", padx=6)
            ctk.CTkButton(
                atalhos,
                text="Remover selecionada",
                width=160,
                command=self._remover_selecionada,
            ).pack(side="left", padx=6)
            if self.on_extrair_pagina:
                ctk.CTkButton(
                    atalhos,
                    text="Virar outra nota",
                    width=140,
                    command=self._extrair_selecionada,
                ).pack(side="left", padx=6)

        self.area = ctk.CTkScrollableFrame(self, fg_color=COR_FUNDO_SECUNDARIO)
        self.area.pack(fill="both", expand=True, padx=16, pady=8)

        self.lbl_status = ctk.CTkLabel(
            self, text="", font=FONT_DICA, text_color=COR_TEXTO_SECUNDARIO, anchor="w"
        )
        self.lbl_status.pack(fill="x", padx=16, pady=(0, 4))

        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(fill="x", padx=16, pady=(0, 16))
        ctk.CTkButton(
            rodape,
            text="Cancelar",
            width=110,
            fg_color=COR_FUNDO_SECUNDARIO,
            text_color=COR_TEXTO,
            command=self.destroy,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            rodape,
            text="Aplicar",
            width=120,
            fg_color=COR_SUCESSO,
            command=self._aplicar,
        ).pack(side="right")

        self._montar_cards()
        self._atualizar_status()

    def _montar_cards(self) -> None:
        for w in self.area.winfo_children():
            w.destroy()
        self._cards.clear()
        linha: ctk.CTkFrame | None = None
        for i, pagina in enumerate(range(1, self._total + 1)):
            if i % 4 == 0:
                linha = ctk.CTkFrame(self.area, fg_color="transparent")
                linha.pack(fill="x", pady=4)
            card = ctk.CTkFrame(linha, fg_color=COR_FUNDO_CARD, width=190, height=250)
            card.pack(side="left", padx=6, pady=4)
            card.pack_propagate(False)
            self._cards[pagina] = card

            lbl_img = ctk.CTkLabel(card, text="…", width=170, height=170)
            lbl_img.pack(padx=8, pady=(8, 4))
            card._lbl_img = lbl_img  # type: ignore[attr-defined]

            ctk.CTkLabel(card, text=f"Página {pagina}", font=FONT_INTERFACE).pack()

            if self.modo == "paginas":
                var = ctk.BooleanVar(value=pagina in self._usadas)
                chk = ctk.CTkCheckBox(
                    card,
                    text="Usar nesta nota",
                    variable=var,
                    command=lambda p=pagina, v=var: self._toggle_uso(p, v),
                )
                chk.pack(pady=(2, 8))
                card._var = var  # type: ignore[attr-defined]
            else:
                combo = ctk.CTkComboBox(
                    card,
                    values=[f"Nota {n}" for n in range(1, self._total + 1)],
                    width=140,
                    command=lambda valor, p=pagina: self._set_grupo(p, valor),
                )
                combo.set(f"Nota {self._grupo[pagina]}")
                combo.pack(pady=(2, 8))
                card._combo = combo  # type: ignore[attr-defined]

            for widget in (card, lbl_img):
                widget.bind("<Button-1>", lambda _e, p=pagina: self._selecionar(p))

        self._pintar_selecao()

    def _carregar_miniaturas(self) -> None:
        for pagina in range(1, self._total + 1):
            card = self._cards.get(pagina)
            if card is None:
                continue
            try:
                img = carregar_pagina_nota(
                    self.receipt, pagina, scale=0.35, aplicar_rotacao=True
                )
                img.thumbnail((168, 168), Image.Resampling.LANCZOS)
                photo = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                self._thumbs[pagina] = photo
                card._lbl_img.configure(image=photo, text="")  # type: ignore[attr-defined]
            except Exception:
                card._lbl_img.configure(text=f"Pág. {pagina}")  # type: ignore[attr-defined]
            self.update_idletasks()
        self._atualizar_status()

    def _selecionar(self, pagina: int) -> None:
        self._selecionada = pagina
        self._pintar_selecao()
        self._atualizar_status()

    def _pintar_selecao(self) -> None:
        for pagina, card in self._cards.items():
            if pagina == self._selecionada:
                card.configure(border_width=2, border_color=COR_PRIMARIA)
            else:
                card.configure(border_width=0)

    def _toggle_uso(self, pagina: int, var: ctk.BooleanVar) -> None:
        if var.get():
            self._usadas.add(pagina)
        else:
            if len(self._usadas) <= 1 and pagina in self._usadas:
                var.set(True)
                messagebox.showinfo(
                    "Páginas",
                    "A nota precisa de pelo menos uma página.",
                    parent=self,
                )
                return
            self._usadas.discard(pagina)
        self._atualizar_status()

    def _set_grupo(self, pagina: int, valor: str) -> None:
        try:
            n = int(str(valor).replace("Nota", "").strip())
        except ValueError:
            n = 1
        self._grupo[pagina] = max(1, n)
        self._atualizar_status()

    def _usar_todas(self) -> None:
        self._usadas = set(range(1, self._total + 1))
        for pagina, card in self._cards.items():
            var = getattr(card, "_var", None)
            if var is not None:
                var.set(True)
        self._atualizar_status()

    def _usar_so_selecionada(self) -> None:
        self._usadas = {self._selecionada}
        for pagina, card in self._cards.items():
            var = getattr(card, "_var", None)
            if var is not None:
                var.set(pagina == self._selecionada)
        self._atualizar_status()

    def _remover_selecionada(self) -> None:
        if len(self._usadas) <= 1:
            messagebox.showinfo("Páginas", "A nota precisa de pelo menos uma página.", parent=self)
            return
        self._usadas.discard(self._selecionada)
        card = self._cards.get(self._selecionada)
        var = getattr(card, "_var", None) if card else None
        if var is not None:
            var.set(False)
        restantes = sorted(self._usadas)
        if restantes:
            self._selecionada = restantes[0]
        self._pintar_selecao()
        self._atualizar_status()

    def _extrair_selecionada(self) -> None:
        if not self.on_extrair_pagina:
            return
        if self._selecionada not in self._usadas:
            messagebox.showinfo(
                "Páginas",
                "Selecione uma página que ainda pertence a esta nota.",
                parent=self,
            )
            return
        if len(self._usadas) <= 1:
            messagebox.showinfo(
                "Páginas",
                "Esta nota já tem só uma página.",
                parent=self,
            )
            return
        if not messagebox.askyesno(
            "Virar outra nota",
            f"A página {self._selecionada} sai desta nota e vira um comprovante separado.\n"
            "Os dados lidos serão pedidos de novo na extração.",
            parent=self,
        ):
            return
        self.on_extrair_pagina(self._selecionada)
        self.destroy()

    def _tudo_junto(self) -> None:
        for p in range(1, self._total + 1):
            self._grupo[p] = 1
            card = self._cards.get(p)
            combo = getattr(card, "_combo", None) if card else None
            if combo is not None:
                combo.set("Nota 1")
        self._atualizar_status()

    def _uma_por_pagina(self) -> None:
        for p in range(1, self._total + 1):
            self._grupo[p] = p
            card = self._cards.get(p)
            combo = getattr(card, "_combo", None) if card else None
            if combo is not None:
                combo.set(f"Nota {p}")
        self._atualizar_status()

    def _grupos_divisao(self) -> list[list[int]]:
        buckets: dict[int, list[int]] = {}
        for pagina in range(1, self._total + 1):
            buckets.setdefault(self._grupo.get(pagina, 1), []).append(pagina)
        return [buckets[k] for k in sorted(buckets) if buckets[k]]

    def _atualizar_status(self) -> None:
        if self.modo == "paginas":
            usadas = sorted(self._usadas)
            self.lbl_status.configure(
                text=(
                    f"{len(usadas)} de {self._total} página(s) nesta nota"
                    f"  ·  selecionada: {self._selecionada}"
                    f"  ·  rotação da selecionada: {rotacao_da_pagina(self.receipt, self._selecionada)}°"
                )
            )
        else:
            grupos = self._grupos_divisao()
            partes = [f"Nota {i + 1}: págs. {', '.join(str(p) for p in g)}" for i, g in enumerate(grupos)]
            self.lbl_status.configure(text="  ·  ".join(partes) if partes else "")

    def _aplicar(self) -> None:
        if self.modo == "paginas":
            paginas = sorted(self._usadas)
            if not paginas:
                messagebox.showwarning("Páginas", "Marque pelo menos uma página.", parent=self)
                return
            if self.on_aplicar_paginas:
                self.on_aplicar_paginas(paginas)
            self.destroy()
            return

        grupos = self._grupos_divisao()
        if len(grupos) < 2:
            messagebox.showinfo(
                "Dividir PDF",
                "Tudo está no mesmo grupo — a nota continua única.\n"
                "Para dividir, coloque páginas em «Nota 2», «Nota 3»… "
                "ou use «Uma nota por página».",
                parent=self,
            )
            return
        if self.on_dividir:
            self.on_dividir(grupos)
        self.destroy()
