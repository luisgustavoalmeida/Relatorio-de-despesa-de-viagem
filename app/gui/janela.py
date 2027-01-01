"""Tamanho da janela conforme a área útil do monitor e a escala da tela."""

from __future__ import annotations

import sys
import tkinter as tk
from typing import Any

from app.settings import load_user_settings, patch_user_settings

MARGEM_TELA = 12


def altura_barra_titulo() -> int:
    """Altura aproximada da barra de título, em pixels da tela."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            user32 = ctypes.windll.user32
            # SM_CYCAPTION + SM_CYSIZEFRAME + SM_CXPADDEDBORDER
            return max(32, int(user32.GetSystemMetrics(4) + user32.GetSystemMetrics(33) + user32.GetSystemMetrics(92)))
        except Exception:
            pass
    return 40


def escala_janela(janela: tk.Misc) -> float:
    """Fator de escala da janela (1.0 = 100%)."""
    try:
        valor = float(janela._get_window_scaling())  # type: ignore[attr-defined]
        if valor > 0:
            return valor
    except Exception:
        pass
    return 1.0


def area_util_monitor(janela: tk.Misc) -> tuple[int, int, int, int]:
    """Área útil do monitor da janela, em pixels da tela: x, y, largura, altura."""
    janela.update_idletasks()
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [
                    ("left", wintypes.LONG),
                    ("top", wintypes.LONG),
                    ("right", wintypes.LONG),
                    ("bottom", wintypes.LONG),
                ]

            class MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", RECT),
                    ("rcWork", RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            hwnd = wintypes.HWND(janela.winfo_id())
            monitor = ctypes.windll.user32.MonitorFromWindow(hwnd, 2)
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if ctypes.windll.user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                work = info.rcWork
                return (
                    int(work.left),
                    int(work.top),
                    int(work.right - work.left),
                    int(work.bottom - work.top),
                )
        except Exception:
            pass
    return 0, 0, int(janela.winfo_screenwidth()), int(janela.winfo_screenheight())


def _limites_logicos(janela: tk.Misc) -> tuple[int, int, int, int, float]:
    x, y, largura, altura = area_util_monitor(janela)
    escala = escala_janela(janela)
    titulo = altura_barra_titulo()
    max_w = max(320, int((largura - MARGEM_TELA * 2) / escala))
    max_h = max(240, int((altura - titulo - MARGEM_TELA * 2) / escala))
    return x, y, max_w, max_h, escala


def _parse_geometria(texto: str) -> tuple[int, int, int | None, int | None]:
    bruto = (texto or "").strip()
    tamanho, _, pos = bruto.partition("+")
    if "-" in tamanho:
        tamanho = tamanho.split("-", 1)[0]
    partes = tamanho.lower().split("x")
    largura = int(float(partes[0]))
    altura = int(float(partes[1]))
    if not pos:
        return largura, altura, None, None
    coords = pos.replace("-", "+-").split("+")
    nums = [int(c) for c in coords if c]
    if len(nums) < 2:
        return largura, altura, None, None
    return largura, altura, nums[0], nums[1]


def encaixar_janela(
    janela: tk.Misc,
    largura: int,
    altura: int,
    *,
    min_largura: int | None = None,
    min_altura: int | None = None,
    x: int | None = None,
    y: int | None = None,
) -> None:
    """Garante que a janela caiba na área útil, já considerando a escala."""
    mx, my, max_w, max_h, escala = _limites_logicos(janela)
    if min_largura is not None and min_altura is not None:
        janela.minsize(min(min_largura, max_w), min(min_altura, max_h))  # type: ignore[attr-defined]
    largura = max(320, min(int(largura), max_w))
    altura = max(240, min(int(altura), max_h))
    fisico_w = int(round(largura * escala))
    fisico_h = int(round(altura * escala))
    area_x, area_y, area_w, area_h = mx, my, *_limites_area(janela)
    if x is None or y is None:
        x = area_x + max(0, (area_w - fisico_w) // 2)
        y = area_y + max(0, (area_h - fisico_h - altura_barra_titulo()) // 2)
    x = min(max(int(x), area_x), area_x + max(0, area_w - fisico_w))
    y = min(max(int(y), area_y), area_y + max(0, area_h - fisico_h))
    janela.geometry(f"{largura}x{altura}+{x}+{y}")  # type: ignore[attr-defined]


def _limites_area(janela: tk.Misc) -> tuple[int, int]:
    _x, _y, largura, altura = area_util_monitor(janela)
    return largura, altura


def encaixar_dialogo(dlg: tk.Misc) -> None:
    """Reduz e centraliza um diálogo que não caiba no monitor atual."""
    try:
        dlg.update_idletasks()
        largura, altura, _x, _y = _parse_geometria(dlg.geometry())  # type: ignore[attr-defined]
        mins = None
        try:
            mins = dlg.minsize()  # type: ignore[attr-defined]
        except Exception:
            mins = None
        min_w = mins[0] if mins else None
        min_h = mins[1] if mins else None
        encaixar_janela(dlg, largura, altura, min_largura=min_w, min_altura=min_h)
        try:
            dlg.lift()
            dlg.focus_force()
        except Exception:
            pass
    except Exception:
        pass


def agendar_encaixe_dialogo(dlg: tk.Misc) -> None:
    try:
        dlg.after(20, lambda: encaixar_dialogo(dlg))
    except Exception:
        pass


def janela_cabe_na_tela(janela: tk.Misc) -> bool:
    try:
        if str(janela.state()) == "zoomed":  # type: ignore[attr-defined]
            return True
        janela.update_idletasks()
        area_x, area_y, area_w, area_h = area_util_monitor(janela)
        x = int(janela.winfo_rootx())
        y = int(janela.winfo_rooty())
        largura = int(janela.winfo_width())
        altura = int(janela.winfo_height())
        # A barra de título fica acima da área cliente.
        topo = y - altura_barra_titulo()
        return (
            x >= area_x - 8
            and topo >= area_y - 8
            and x + largura <= area_x + area_w + 8
            and y + altura <= area_y + area_h + 8
        )
    except Exception:
        return True


def garantir_janela_na_tela(janela: tk.Misc) -> None:
    """Recoloca a janela se o tamanho restaurado passar da área útil."""
    try:
        if str(janela.state()) == "zoomed":  # type: ignore[attr-defined]
            return
        if janela_cabe_na_tela(janela):
            return
        largura, altura, x, y = _parse_geometria(janela.geometry())  # type: ignore[attr-defined]
        encaixar_janela(janela, largura, altura, min_largura=900, min_altura=600, x=x, y=y)
    except Exception:
        pass


def restaurar_janela_principal(janela: tk.Misc) -> None:
    """Abre a janela no tamanho salvo, ou maximizada se ainda não houver preferência."""
    dados = load_user_settings().get("janela") or {}
    geometria = str(dados.get("geometria") or "")
    maximizada = bool(dados.get("maximizada", True))
    try:
        if geometria:
            largura, altura, x, y = _parse_geometria(geometria)
            encaixar_janela(
                janela,
                largura,
                altura,
                min_largura=900,
                min_altura=600,
                x=x,
                y=y,
            )
        else:
            _mx, _my, max_w, max_h, _sc = _limites_logicos(janela)
            encaixar_janela(janela, min(1280, max_w), min(800, max_h), min_largura=900, min_altura=600)
            maximizada = True
        if maximizada:
            # O tamanho normal, usado ao restaurar, também precisa caber na tela.
            if not geometria:
                _mx, _my, max_w, max_h, _sc = _limites_logicos(janela)
                encaixar_janela(janela, min(1280, max_w), min(760, max_h), min_largura=900, min_altura=600)
            janela.state("zoomed")  # type: ignore[attr-defined]
        garantir_janela_na_tela(janela)
        try:
            janela.after(180, lambda: garantir_janela_na_tela(janela))
        except Exception:
            pass
    except Exception:
        try:
            janela.state("zoomed")  # type: ignore[attr-defined]
        except Exception:
            pass


def salvar_janela_principal(janela: tk.Misc) -> None:
    """Guarda tamanho, posição e se a janela estava maximizada."""
    try:
        estado = str(janela.state())  # type: ignore[attr-defined]
    except Exception:
        estado = "normal"
    maximizada = estado == "zoomed"
    geometria = ""
    try:
        geometria = str(janela.geometry())  # type: ignore[attr-defined]
    except Exception:
        geometria = ""
    if maximizada:
        anterior = str((load_user_settings().get("janela") or {}).get("geometria") or "")
        if anterior:
            geometria = anterior
    if not geometria:
        return
    atual: dict[str, Any] = {"geometria": geometria, "maximizada": maximizada}
    try:
        patch_user_settings({"janela": atual})
    except Exception:
        pass
