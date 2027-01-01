"""Guia de diárias de alimentação: período, valores coloridos e calendário."""

from __future__ import annotations

import calendar
from datetime import date
from tkinter import colorchooser, messagebox

import customtkinter as ctk

from app.gui.tema import (
    COR_FUNDO_CARD,
    COR_FUNDO_SECUNDARIO,
    COR_PRIMARIA,
    COR_PRIMARIA_HOVER,
    COR_TEXTO,
    COR_TEXTO_SECUNDARIO,
    FONT_DICA,
    FONT_INTERFACE,
    FONT_TITULO,
    RAIO_BORDA,
    opcoes_campo_entrada_ctk,
)
from app.models.diaria import (
    DiaDiaria,
    ValorDiaria,
    formatar_data_br,
    garantir_cores_unicas,
    normalizar_cor,
    novo_id,
    parse_data_usuario,
    proxima_cor_livre,
    valores_sugeridos,
)
from app.storage import format_brl

_DIAS_SEMANA = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
_MESES = (
    "",
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)


class PainelDiarias(ctk.CTkScrollableFrame):
    """Calendário para marcar cada dia com o valor de diária correspondente."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._valor_selecionado: str | None = None
        self._mes_visivel: date | None = None
        self._botoes_dia: dict[str, ctk.CTkButton] = {}
        self._linhas_valor: list[dict] = []
        self._gravacao_apos: str | None = None
        self._valores_na_tela: tuple | None = None
        self.grid_columnconfigure(0, weight=1)
        self._montar()
        self.bind("<Configure>", self._ajustar_quebra, add="+")

    def _trip(self):
        return self.app.trip

    def _ajustar_quebra(self, event=None) -> None:
        if event is not None and event.widget is not self:
            return
        try:
            largura = max(280, int(self.winfo_width()) - 48)
        except Exception:
            return
        for filho in self.winfo_children():
            self._aplicar_quebra(filho, largura)

    def _aplicar_quebra(self, widget, largura: int) -> None:
        try:
            if isinstance(widget, ctk.CTkLabel):
                atual = int(float(widget.cget("wraplength") or 0))
                if atual > 0:
                    widget.configure(wraplength=largura)
        except Exception:
            pass
        try:
            filhos = widget.winfo_children()
        except Exception:
            return
        for filho in filhos:
            self._aplicar_quebra(filho, max(240, largura - 24))

    def _montar(self) -> None:
        ctk.CTkLabel(self, text="Diárias de alimentação", font=FONT_TITULO, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=12, pady=(12, 2)
        )
        ctk.CTkLabel(
            self,
            text=(
                "Informe o período, cadastre cada valor e marque no calendário os dias daquele valor. "
                "A nota de refeição não reduz a diária."
            ),
            font=FONT_DICA,
            text_color=COR_TEXTO_SECUNDARIO,
            anchor="w",
            wraplength=720,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

        periodo = ctk.CTkFrame(self, fg_color=COR_FUNDO_CARD, corner_radius=RAIO_BORDA)
        periodo.grid(row=2, column=0, sticky="ew", padx=8, pady=6)
        periodo.grid_columnconfigure(1, weight=1)
        periodo.grid_columnconfigure(3, weight=1)
        ctk.CTkLabel(periodo, text="Período das diárias", font=FONT_INTERFACE, anchor="w").grid(
            row=0, column=0, columnspan=5, sticky="w", padx=14, pady=(12, 4)
        )
        ctk.CTkLabel(periodo, text="Início", font=FONT_DICA, text_color=COR_TEXTO_SECUNDARIO).grid(
            row=1, column=0, sticky="w", padx=(14, 6), pady=(0, 12)
        )
        self.ent_inicio = ctk.CTkEntry(periodo, placeholder_text="DD/MM/AAAA", **opcoes_campo_entrada_ctk())
        self.ent_inicio.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(0, 12))
        ctk.CTkLabel(periodo, text="Fim", font=FONT_DICA, text_color=COR_TEXTO_SECUNDARIO).grid(
            row=1, column=2, sticky="w", padx=(0, 6), pady=(0, 12)
        )
        self.ent_fim = ctk.CTkEntry(periodo, placeholder_text="DD/MM/AAAA", **opcoes_campo_entrada_ctk())
        self.ent_fim.grid(row=1, column=3, sticky="ew", padx=(0, 12), pady=(0, 12))
        ctk.CTkButton(
            periodo,
            text="Usar este período",
            width=150,
            fg_color=COR_PRIMARIA,
            hover_color=COR_PRIMARIA_HOVER,
            command=self._aplicar_periodo,
        ).grid(row=1, column=4, sticky="e", padx=(0, 14), pady=(0, 12))
        self.lbl_periodo = ctk.CTkLabel(
            periodo, text="", font=FONT_DICA, text_color=COR_TEXTO_SECUNDARIO, anchor="w"
        )
        self.lbl_periodo.grid(row=2, column=0, columnspan=5, sticky="ew", padx=14, pady=(0, 12))

        valores = ctk.CTkFrame(self, fg_color=COR_FUNDO_CARD, corner_radius=RAIO_BORDA)
        valores.grid(row=3, column=0, sticky="ew", padx=8, pady=6)
        valores.grid_columnconfigure(0, weight=1)
        topo_val = ctk.CTkFrame(valores, fg_color="transparent")
        topo_val.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        topo_val.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(topo_val, text="Valores e legenda", font=FONT_INTERFACE, anchor="w").grid(
            row=0, column=0, sticky="w", padx=4
        )
        ctk.CTkButton(
            topo_val,
            text="Adicionar valor",
            width=140,
            command=self._adicionar_valor,
        ).grid(row=0, column=1, sticky="e", padx=4)
        ctk.CTkLabel(
            valores,
            text="Escolha um valor e clique nos dias. Para corrigir, escolha o valor certo e clique de novo. Clicar no mesmo valor desmarca o dia. Clique no quadrado da cor para alterar a legenda.",
            font=FONT_DICA,
            text_color=COR_TEXTO_SECUNDARIO,
            anchor="w",
            wraplength=700,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))
        self.frame_valores = ctk.CTkFrame(valores, fg_color="transparent")
        self.frame_valores.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 12))
        self.frame_valores.grid_columnconfigure(1, weight=1)

        resumo = ctk.CTkFrame(self, fg_color=COR_FUNDO_CARD, corner_radius=RAIO_BORDA)
        resumo.grid(row=4, column=0, sticky="ew", padx=8, pady=6)
        resumo.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(resumo, text="Conta para o RDV", font=FONT_INTERFACE, anchor="w").grid(
            row=0, column=0, sticky="w", padx=14, pady=(12, 4)
        )
        self.lbl_resumo = ctk.CTkLabel(
            resumo, text="", font=FONT_INTERFACE, anchor="w", justify="left", text_color=COR_TEXTO
        )
        self.lbl_resumo.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 12))

        cal = ctk.CTkFrame(self, fg_color=COR_FUNDO_CARD, corner_radius=RAIO_BORDA)
        cal.grid(row=5, column=0, sticky="ew", padx=8, pady=6)
        cal.grid_columnconfigure(0, weight=1)
        nav = ctk.CTkFrame(cal, fg_color="transparent")
        nav.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        nav.grid_columnconfigure(1, weight=1)
        ctk.CTkButton(nav, text="Mês anterior", width=120, command=lambda: self._mudar_mes(-1)).grid(
            row=0, column=0, padx=4
        )
        self.lbl_mes = ctk.CTkLabel(nav, text="Calendário", font=FONT_INTERFACE)
        self.lbl_mes.grid(row=0, column=1)
        ctk.CTkButton(nav, text="Próximo mês", width=120, command=lambda: self._mudar_mes(1)).grid(
            row=0, column=2, padx=4
        )
        self.frame_cal = ctk.CTkFrame(cal, fg_color="transparent")
        self.frame_cal.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        for i in range(7):
            self.frame_cal.grid_columnconfigure(i, weight=1)
        acoes = ctk.CTkFrame(cal, fg_color="transparent")
        acoes.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 12))
        ctk.CTkButton(acoes, text="Limpar todas as marcações", width=210, command=self._limpar_tudo).pack(
            side="left", padx=4
        )

        ctk.CTkLabel(self, text="", height=8).grid(row=6, column=0)

    def _assinatura_tela(self) -> tuple:
        trip = self._trip()
        return (
            trip.inicio_contratual,
            trip.termino_contratual,
            tuple((v.id, v.nome, v.valor, v.cor) for v in trip.diaria_valores),
            tuple((d.data, d.valor_id) for d in trip.diarias),
            None if self._mes_visivel is None else self._mes_visivel.isoformat(),
        )

    def recarregar_se_preciso(self) -> None:
        if self._botoes_dia and getattr(self, "_assinatura_vista", None) == self._assinatura_tela():
            return
        self.recarregar()

    def recarregar(self) -> None:
        trip = self._trip()
        if not trip.diaria_valores:
            trip.diaria_valores = valores_sugeridos()
        if garantir_cores_unicas(trip.diaria_valores) and trip.pasta_raiz:
            self._agendar_gravacao()
        self.ent_inicio.delete(0, "end")
        self.ent_fim.delete(0, "end")
        if trip.inicio_contratual:
            self.ent_inicio.insert(0, formatar_data_br(trip.inicio_contratual) or str(trip.inicio_contratual))
        if trip.termino_contratual:
            self.ent_fim.insert(0, formatar_data_br(trip.termino_contratual) or str(trip.termino_contratual))
        inicio = parse_data_usuario(trip.inicio_contratual)
        if inicio and (self._mes_visivel is None or not self._mes_no_periodo(self._mes_visivel)):
            self._mes_visivel = date(inicio.year, inicio.month, 1)
        if self._valor_selecionado not in {v.id for v in trip.diaria_valores}:
            self._valor_selecionado = trip.diaria_valores[0].id if trip.diaria_valores else None
        self._desenhar_valores()
        self._desenhar_calendario()
        self._atualizar_resumo()
        self._assinatura_vista = self._assinatura_tela()

    def _periodo(self) -> tuple[date | None, date | None]:
        return parse_data_usuario(self._trip().inicio_contratual), parse_data_usuario(
            self._trip().termino_contratual
        )

    def _mes_no_periodo(self, mes: date) -> bool:
        inicio, fim = self._periodo()
        if not inicio or not fim:
            return False
        primeiro = date(mes.year, mes.month, 1)
        ultimo_dia = calendar.monthrange(mes.year, mes.month)[1]
        ultimo = date(mes.year, mes.month, ultimo_dia)
        return ultimo >= inicio and primeiro <= fim

    def _aplicar_periodo(self) -> None:
        if not self._trip().pasta_raiz:
            messagebox.showinfo("Diárias", "Abra um projeto antes de lançar as diárias.")
            return
        inicio = parse_data_usuario(self.ent_inicio.get())
        fim = parse_data_usuario(self.ent_fim.get())
        if not inicio or not fim:
            messagebox.showerror("Período", "Informe início e fim no formato DD/MM/AAAA.")
            return
        if fim < inicio:
            messagebox.showerror("Período", "A data de fim não pode ser anterior à data de início.")
            return
        trip = self._trip()
        trip.inicio_contratual = inicio.isoformat()
        trip.termino_contratual = fim.isoformat()
        trip.diarias = [
            dia
            for dia in trip.diarias
            if (d := parse_data_usuario(dia.data)) is not None and inicio <= d <= fim
        ]
        self._sincronizar_datas_cabecalho()
        self._mes_visivel = date(inicio.year, inicio.month, 1)
        self._gravar()
        self.recarregar()
        qtd = len(list(self._dias_periodo()))
        self.app._set_status(f"Período das diárias: {qtd} dia(s) entre {formatar_data_br(inicio)} e {formatar_data_br(fim)}.")

    def _sincronizar_datas_cabecalho(self) -> None:
        widgets = getattr(self.app, "_widgets_cabecalho", {})
        for campo in ("inicio_contratual", "termino_contratual"):
            entry = widgets.get(campo)
            if entry is None:
                continue
            entry.delete(0, "end")
            valor = getattr(self._trip(), campo, None)
            if valor:
                entry.insert(0, str(valor))

    def _dias_periodo(self):
        inicio, fim = self._periodo()
        if not inicio or not fim or fim < inicio:
            return []
        dias = []
        atual = inicio
        while atual <= fim:
            dias.append(atual)
            atual = date.fromordinal(atual.toordinal() + 1)
        return dias

    def _ler_valor_entry(self, texto: str) -> float | None:
        bruto = (texto or "").strip()
        if not bruto:
            return None
        return self.app._parse_brl_input(bruto)

    def _salvar_valores_da_tela(self) -> bool:
        trip = self._trip()
        novos: list[ValorDiaria] = []
        for item in getattr(self, "_linhas_valor", []):
            nome = item["nome"].get().strip() or "Valor"
            try:
                valor = self._ler_valor_entry(item["valor"].get())
            except ValueError:
                messagebox.showerror("Valor da diária", f"Valor inválido em «{nome}». Use 80,00.")
                return False
            if valor is not None and valor < 0:
                messagebox.showerror("Valor da diária", "O valor da diária não pode ser negativo.")
                return False
            novos.append(ValorDiaria(id=item["id"], nome=nome, valor=valor, cor=item["cor"]))
        if novos:
            trip.diaria_valores = novos
        return True

    def _desenhar_valores(self) -> None:
        for w in self.frame_valores.winfo_children():
            w.destroy()
        self._linhas_valor = []
        trip = self._trip()
        resumo = {item.id: (qtd, sub) for item, qtd, sub in trip.resumo_diarias()}
        for i, valor in enumerate(trip.diaria_valores):
            linha = ctk.CTkFrame(
                self.frame_valores,
                fg_color=COR_FUNDO_SECUNDARIO if valor.id == self._valor_selecionado else "transparent",
                corner_radius=8,
            )
            linha.grid(row=i, column=0, sticky="ew", pady=3)
            linha.grid_columnconfigure(2, weight=1)
            amostra = ctk.CTkButton(
                linha,
                text="",
                width=28,
                height=28,
                corner_radius=6,
                fg_color=valor.cor,
                hover_color=valor.cor,
                command=lambda vid=valor.id: self._editar_cor(vid),
            )
            amostra.grid(row=0, column=0, padx=(8, 6), pady=6)
            nome = ctk.CTkEntry(linha, width=180, **opcoes_campo_entrada_ctk())
            nome.insert(0, valor.nome)
            nome.grid(row=0, column=1, padx=4, pady=6)
            campo_valor = ctk.CTkEntry(linha, width=110, placeholder_text="0,00", **opcoes_campo_entrada_ctk())
            if valor.valor is not None:
                campo_valor.insert(0, f"{valor.valor:.2f}".replace(".", ","))
            campo_valor.grid(row=0, column=2, sticky="w", padx=4, pady=6)
            qtd, sub = resumo.get(valor.id, (0, 0.0))
            ctk.CTkLabel(
                linha,
                text=f"{qtd} dia(s) · {format_brl(sub)}",
                font=FONT_DICA,
                text_color=COR_TEXTO_SECUNDARIO,
                width=160,
                anchor="w",
            ).grid(row=0, column=3, padx=6)
            ctk.CTkButton(
                linha,
                text="Usar este valor",
                width=130,
                fg_color=valor.cor,
                hover_color=valor.cor,
                command=lambda vid=valor.id: self._selecionar_valor(vid),
            ).grid(row=0, column=4, padx=4, pady=6)
            ctk.CTkButton(
                linha,
                text="Remover",
                width=90,
                fg_color="transparent",
                border_width=1,
                text_color=COR_TEXTO,
                command=lambda vid=valor.id: self._remover_valor(vid),
            ).grid(row=0, column=5, padx=(4, 8), pady=6)
            nome.bind("<FocusOut>", lambda _e: self._confirmar_edicao_valores())
            campo_valor.bind("<FocusOut>", lambda _e: self._confirmar_edicao_valores())
            self._linhas_valor.append(
                {
                    "id": valor.id,
                    "nome": nome,
                    "valor": campo_valor,
                    "cor": valor.cor,
                    "linha": linha,
                    "lbl_conta": linha.grid_slaves(row=0, column=3)[0],
                    "amostra": amostra,
                    "btn_usar": linha.grid_slaves(row=0, column=4)[0],
                }
            )
        self._valores_na_tela = self._assinatura_valores()

    def _assinatura_valores(self) -> tuple:
        itens = []
        for item in self._linhas_valor:
            itens.append((item["id"], item["nome"].get().strip(), item["valor"].get().strip()))
        return tuple(itens)

    def _atualizar_contas_valores(self) -> None:
        resumo = {item.id: (qtd, sub) for item, qtd, sub in self._trip().resumo_diarias()}
        for item in self._linhas_valor:
            qtd, sub = resumo.get(item["id"], (0, 0.0))
            item["lbl_conta"].configure(text=f"{qtd} dia(s) · {format_brl(sub)}")
            item["linha"].configure(
                fg_color=COR_FUNDO_SECUNDARIO if item["id"] == self._valor_selecionado else "transparent"
            )

    def _editar_cor(self, valor_id: str) -> None:
        if not self._salvar_valores_da_tela():
            return
        alvo = next((v for v in self._trip().diaria_valores if v.id == valor_id), None)
        if alvo is None:
            return
        _rgb, escolhida = colorchooser.askcolor(
            color=alvo.cor,
            title=f"Cor da legenda — {alvo.nome}",
            parent=self.app,
        )
        cor = normalizar_cor(escolhida)
        if not cor:
            return
        usadas = {
            normalizar_cor(v.cor)
            for v in self._trip().diaria_valores
            if v.id != valor_id
        }
        if cor in usadas:
            messagebox.showinfo(
                "Cor da legenda",
                "Essa cor já está em uso em outro valor. Escolha uma cor diferente.",
            )
            return
        alvo.cor = cor
        for item in self._linhas_valor:
            if item["id"] != valor_id:
                continue
            item["cor"] = cor
            item["amostra"].configure(fg_color=cor, hover_color=cor)
            item["btn_usar"].configure(fg_color=cor, hover_color=cor)
        # Reconstrói o mês para os dias já marcados assumirem a cor nova.
        self._desenhar_calendario()
        self._agendar_gravacao()

    def _selecionar_valor(self, valor_id: str) -> None:
        if not self._salvar_valores_da_tela():
            return
        self._valor_selecionado = valor_id
        self._atualizar_contas_valores()
        self._agendar_gravacao()

    def _confirmar_edicao_valores(self) -> None:
        if self._assinatura_valores() == self._valores_na_tela:
            return
        if not self._salvar_valores_da_tela():
            return
        self._valores_na_tela = self._assinatura_valores()
        self._atualizar_contas_valores()
        self._atualizar_resumo()
        self._agendar_gravacao()

    def _adicionar_valor(self) -> None:
        if not self._salvar_valores_da_tela():
            return
        trip = self._trip()
        indice = len(trip.diaria_valores)
        novo = ValorDiaria(
            id=novo_id(),
            nome=f"Valor {indice + 1}",
            valor=None,
            cor=proxima_cor_livre(v.cor for v in trip.diaria_valores),
        )
        trip.diaria_valores.append(novo)
        self._valor_selecionado = novo.id
        self._gravar()
        self.recarregar()

    def _remover_valor(self, valor_id: str) -> None:
        trip = self._trip()
        if len(trip.diaria_valores) <= 1:
            messagebox.showinfo("Diárias", "Mantenha pelo menos um valor para marcar os dias.")
            return
        alvo = next((v for v in trip.diaria_valores if v.id == valor_id), None)
        if alvo is None:
            return
        if not messagebox.askyesno(
            "Remover valor",
            f"Remover «{alvo.nome}»? Os dias marcados com essa cor ficam sem diária.",
        ):
            return
        if not self._salvar_valores_da_tela():
            return
        trip.diaria_valores = [v for v in trip.diaria_valores if v.id != valor_id]
        trip.diarias = [d for d in trip.diarias if d.valor_id != valor_id]
        if self._valor_selecionado == valor_id:
            self._valor_selecionado = trip.diaria_valores[0].id if trip.diaria_valores else None
        self._gravar()
        self.recarregar()

    def _mapa_dias(self) -> dict[str, str]:
        return {d.data: d.valor_id for d in self._trip().diarias}

    def _desenhar_calendario(self) -> None:
        for w in self.frame_cal.winfo_children():
            w.destroy()
        self._botoes_dia = {}
        inicio, fim = self._periodo()
        if not inicio or not fim:
            self.lbl_mes.configure(text="Informe o período")
            self.lbl_periodo.configure(text="Preencha início e fim e use o período para montar o calendário.")
            ctk.CTkLabel(
                self.frame_cal,
                text="O calendário aparece depois que o período for confirmado.",
                text_color=COR_TEXTO_SECUNDARIO,
                anchor="w",
            ).grid(row=0, column=0, columnspan=7, sticky="w", padx=4, pady=8)
            return

        qtd_periodo = (fim - inicio).days + 1
        self.lbl_periodo.configure(
            text=f"{qtd_periodo} dia(s) no período. Marque só os dias que terão diária."
        )
        if self._mes_visivel is None or not self._mes_no_periodo(self._mes_visivel):
            self._mes_visivel = date(inicio.year, inicio.month, 1)
        mes = self._mes_visivel
        self.lbl_mes.configure(text=f"{_MESES[mes.month]} {mes.year}")

        for i, nome in enumerate(_DIAS_SEMANA):
            ctk.CTkLabel(self.frame_cal, text=nome, font=FONT_DICA, text_color=COR_TEXTO_SECUNDARIO).grid(
                row=0, column=i, pady=(0, 4)
            )

        valores = {v.id: v for v in self._trip().diaria_valores}
        marcados = self._mapa_dias()
        semanas = calendar.Calendar(firstweekday=0).monthdatescalendar(mes.year, mes.month)
        for r, semana in enumerate(semanas, start=1):
            for c, dia in enumerate(semana):
                iso = dia.isoformat()
                no_mes = dia.month == mes.month
                no_periodo = inicio <= dia <= fim
                valor = valores.get(marcados.get(iso, ""))
                if not no_mes:
                    texto = ""
                    estado = "disabled"
                    cor = COR_FUNDO_CARD
                    hover = COR_FUNDO_CARD
                    texto_cor = COR_TEXTO_SECUNDARIO
                elif not no_periodo:
                    texto = str(dia.day)
                    estado = "disabled"
                    cor = COR_FUNDO_SECUNDARIO
                    hover = COR_FUNDO_SECUNDARIO
                    texto_cor = COR_TEXTO_SECUNDARIO
                elif valor is not None:
                    texto = str(dia.day)
                    estado = "normal"
                    cor = valor.cor
                    hover = valor.cor
                    texto_cor = "#ffffff"
                else:
                    texto = str(dia.day)
                    estado = "normal"
                    cor = COR_FUNDO_SECUNDARIO
                    hover = ("#d2e3fc", "#3c4a63")
                    texto_cor = COR_TEXTO
                btn = ctk.CTkButton(
                    self.frame_cal,
                    text=texto,
                    width=64,
                    height=42,
                    state=estado,
                    fg_color=cor,
                    hover_color=hover,
                    text_color=texto_cor,
                    command=lambda d=iso: self._clicar_dia(d),
                )
                btn.grid(row=r, column=c, padx=3, pady=3, sticky="ew")
                if no_periodo and no_mes:
                    self._botoes_dia[iso] = btn

    def _mudar_mes(self, delta: int) -> None:
        inicio, fim = self._periodo()
        if not inicio or not fim or self._mes_visivel is None:
            return
        ano = self._mes_visivel.year
        mes = self._mes_visivel.month + delta
        while mes < 1:
            mes += 12
            ano -= 1
        while mes > 12:
            mes -= 12
            ano += 1
        candidato = date(ano, mes, 1)
        if self._mes_no_periodo(candidato):
            self._mes_visivel = candidato
            self._desenhar_calendario()

    def _clicar_dia(self, iso: str) -> None:
        if not self._salvar_valores_da_tela():
            return
        if not self._valor_selecionado:
            messagebox.showinfo("Diárias", "Escolha um valor na legenda antes de marcar o dia.")
            return
        valor = next((v for v in self._trip().diaria_valores if v.id == self._valor_selecionado), None)
        if valor is None:
            return
        if valor.valor is None:
            messagebox.showinfo("Diárias", f"Informe o valor em reais de «{valor.nome}» antes de marcar os dias.")
            return
        trip = self._trip()
        atual = next((d for d in trip.diarias if d.data == iso), None)
        if atual and atual.valor_id == valor.id:
            trip.diarias = [d for d in trip.diarias if d.data != iso]
        else:
            trip.diarias = [d for d in trip.diarias if d.data != iso]
            trip.diarias.append(DiaDiaria(data=iso, valor_id=valor.id))
        self._pintar_dia(iso)
        self._atualizar_contas_valores()
        self._atualizar_resumo()
        self._agendar_gravacao()

    def _limpar_tudo(self) -> None:
        if not self._trip().diarias:
            return
        if not messagebox.askyesno("Limpar marcações", "Desmarcar todos os dias de diária?"):
            return
        self._trip().diarias = []
        for iso in self._botoes_dia:
            self._pintar_dia(iso)
        self._atualizar_contas_valores()
        self._atualizar_resumo()
        self._agendar_gravacao()

    def _atualizar_resumo(self) -> None:
        trip = self._trip()
        inicio, fim = self._periodo()
        if not inicio or not fim:
            self.lbl_resumo.configure(text="Confirme o período para contar as diárias.")
            return
        linhas = [
            f"Período: {formatar_data_br(inicio)} a {formatar_data_br(fim)} · {(fim - inicio).days + 1} dia(s)"
        ]
        for item, qtd, sub in trip.resumo_diarias():
            linhas.append(f"{item.nome}: {qtd} diária(s) × {format_brl(item.valor)} = {format_brl(sub)}")
        qtd = trip.quantidade_diarias()
        linhas.append(f"Quantidade a lançar no RDV: {qtd}")
        linhas.append(f"Total das diárias: {format_brl(trip.total_diarias())}")
        linhas.append(f"Total da viagem (notas + diárias): {format_brl(trip.total_geral())}")
        self.lbl_resumo.configure(text="\n".join(linhas))

    def _pintar_dia(self, iso: str) -> None:
        btn = self._botoes_dia.get(iso)
        if btn is None:
            return
        valor_id = self._mapa_dias().get(iso)
        valor = next((v for v in self._trip().diaria_valores if v.id == valor_id), None)
        if valor is not None:
            btn.configure(fg_color=valor.cor, hover_color=valor.cor, text_color="#ffffff")
        else:
            btn.configure(
                fg_color=COR_FUNDO_SECUNDARIO,
                hover_color=("#d2e3fc", "#3c4a63"),
                text_color=COR_TEXTO,
            )

    def _atualizar_total_na_hora(self) -> None:
        try:
            self.app._atualizar_total_cabecalho()
        except Exception:
            pass

    def _agendar_gravacao(self) -> None:
        self._atualizar_total_na_hora()
        self.cancelar_gravacao_agendada()
        self._gravacao_apos = self.after(400, self.gravar_agora)

    def cancelar_gravacao_agendada(self) -> None:
        if self._gravacao_apos is None:
            return
        try:
            self.after_cancel(self._gravacao_apos)
        except Exception:
            pass
        self._gravacao_apos = None

    def gravar_agora(self) -> None:
        self.cancelar_gravacao_agendada()
        self._gravar()

    def _gravar(self) -> None:
        if not self._trip().pasta_raiz:
            return
        self.app._persist()
        self._atualizar_total_na_hora()
