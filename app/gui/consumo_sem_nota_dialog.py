"""Diálogo para declarar um consumo sem foto ou PDF da nota."""

from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk

from app.duplicates import normalizar_hora
from app.gui.tema import (
    COR_PRIMARIA,
    COR_PRIMARIA_HOVER,
    COR_TEXTO_SECUNDARIO,
    FONT_DICA,
    FONT_INTERFACE,
    FONT_TITULO,
    opcoes_campo_entrada_ctk,
    opcoes_combo_ctk,
)
from app.models.diaria import parse_data_usuario
from app.models.receipt import MOTIVOS_SEM_NOTA


def parse_valor_digitado(texto: str) -> float | None:
    raw = (texto or "").strip()
    if not raw:
        return None
    raw = raw.replace("R$", "").replace(" ", "")
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError("Valor inválido. Use o formato 1234,56.") from exc


class ConsumoSemNotaDialog(ctk.CTkToplevel):
    """Pede os dados de um consumo sem comprovante."""

    def __init__(self, master, categorias: list[str]) -> None:
        super().__init__(master)
        self.title("Incluir consumo sem nota")
        self.geometry("520x640")
        self.minsize(460, 520)
        self.transient(master)
        self.grab_set()
        from app.gui.janela import agendar_encaixe_dialogo

        agendar_encaixe_dialogo(self)
        self.resultado: dict | None = None
        self._categorias = list(categorias) or ["Outros"]
        self._motivo = ctk.StringVar(value="perdida")
        self._build()
        self.after(40, self._focar)
        self.protocol("WM_DELETE_WINDOW", self._cancelar)
        self.bind("<Escape>", lambda _e: self._cancelar())

    def _focar(self) -> None:
        try:
            self.focus_force()
            self.ent_valor.focus_set()
        except Exception:
            pass

    def _build(self) -> None:
        ctk.CTkLabel(self, text="Consumo sem nota", font=FONT_TITULO).pack(
            anchor="w", padx=16, pady=(16, 4)
        )
        ctk.CTkLabel(
            self,
            text="Use quando a nota foi perdida ou o estabelecimento não emite nota. O valor entra no relatório.",
            font=FONT_DICA,
            text_color=COR_TEXTO_SECUNDARIO,
            wraplength=470,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 8))

        corpo = ctk.CTkScrollableFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        corpo.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(corpo, text="Motivo", font=FONT_INTERFACE).grid(
            row=0, column=0, sticky="nw", padx=4, pady=(4, 2)
        )
        motivos = ctk.CTkFrame(corpo, fg_color="transparent")
        motivos.grid(row=0, column=1, sticky="ew", padx=4, pady=(4, 2))
        for chave, rotulo in MOTIVOS_SEM_NOTA.items():
            ctk.CTkRadioButton(
                motivos,
                text=rotulo,
                variable=self._motivo,
                value=chave,
                font=FONT_INTERFACE,
            ).pack(anchor="w", pady=2)

        campos = (
            ("Valor (R$)", "ent_valor", "0,00"),
            ("Data", "ent_data", "DD/MM/AAAA"),
            ("Hora", "ent_hora", "HH:MM, se souber"),
            ("Estabelecimento", "ent_estab", "Nome do local ou do gasto"),
        )
        for i, (rotulo, attr, placeholder) in enumerate(campos, start=1):
            ctk.CTkLabel(corpo, text=rotulo, font=FONT_INTERFACE).grid(
                row=i, column=0, sticky="w", padx=4, pady=4
            )
            entrada = ctk.CTkEntry(
                corpo, placeholder_text=placeholder, **opcoes_campo_entrada_ctk()
            )
            entrada.grid(row=i, column=1, sticky="ew", padx=4, pady=4)
            setattr(self, attr, entrada)

        ctk.CTkLabel(corpo, text="Categoria", font=FONT_INTERFACE).grid(
            row=5, column=0, sticky="w", padx=4, pady=4
        )
        self.cmb_cat = ctk.CTkComboBox(corpo, values=self._categorias, **opcoes_combo_ctk())
        self.cmb_cat.grid(row=5, column=1, sticky="ew", padx=4, pady=4)
        self.cmb_cat.set("Outros" if "Outros" in self._categorias else (self._categorias[0] if self._categorias else "Outros"))

        ctk.CTkLabel(corpo, text="Observações", font=FONT_INTERFACE).grid(
            row=6, column=0, sticky="nw", padx=4, pady=4
        )
        self.txt_obs = ctk.CTkTextbox(corpo, height=80, font=FONT_INTERFACE)
        self.txt_obs.grid(row=6, column=1, sticky="ew", padx=4, pady=4)

        acoes = ctk.CTkFrame(self, fg_color="transparent")
        acoes.pack(fill="x", padx=16, pady=(0, 16))
        ctk.CTkButton(
            acoes,
            text="Cancelar",
            width=120,
            fg_color="#5f6368",
            hover_color="#3c4043",
            command=self._cancelar,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            acoes,
            text="Incluir no relatório",
            width=180,
            fg_color=COR_PRIMARIA,
            hover_color=COR_PRIMARIA_HOVER,
            command=self._confirmar,
        ).pack(side="right")

    def _cancelar(self) -> None:
        self.resultado = None
        self.destroy()

    def _confirmar(self) -> None:
        try:
            valor = parse_valor_digitado(self.ent_valor.get())
        except ValueError as e:
            messagebox.showerror("Valor inválido", str(e), parent=self)
            return
        if valor is None or valor <= 0:
            messagebox.showerror("Valor", "Informe o valor do consumo.", parent=self)
            return

        data = parse_data_usuario(self.ent_data.get())
        if data is None:
            messagebox.showerror(
                "Data",
                "Informe a data no formato DD/MM/AAAA ou AAAA-MM-DD.",
                parent=self,
            )
            return

        hora_raw = self.ent_hora.get().strip()
        hora = ""
        if hora_raw:
            hora_n = normalizar_hora(hora_raw)
            if not hora_n:
                messagebox.showerror("Hora inválida", "Use o formato HH:MM.", parent=self)
                return
            hora = hora_n

        estabelecimento = self.ent_estab.get().strip()
        if not estabelecimento:
            messagebox.showerror(
                "Estabelecimento",
                "Informe o estabelecimento ou uma descrição do consumo.",
                parent=self,
            )
            return

        motivo = self._motivo.get()
        observacoes = self.txt_obs.get("1.0", "end").strip()
        if motivo == "outro" and not observacoes:
            messagebox.showerror(
                "Observações",
                "Descreva o motivo nas observações.",
                parent=self,
            )
            return

        self.resultado = {
            "valor": round(float(valor), 2),
            "data": data.isoformat(),
            "hora": hora,
            "estabelecimento": estabelecimento,
            "categoria": self.cmb_cat.get().strip() or "Outros",
            "motivo": motivo,
            "observacoes": observacoes,
        }
        self.destroy()
