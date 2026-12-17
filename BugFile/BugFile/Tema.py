"""
Tema visual del IDE de BugFile: paleta oscura minimalista, fuentes y estilos ttk.
"""
import tkinter as tk
from tkinter import ttk, font as tkfont

import TiposTokens as lx

# ---------------------------------------------------------------------------
# Paleta
# ---------------------------------------------------------------------------
FONDO = "#141416"        # fondo de la ventana
SUPERFICIE = "#1c1c1f"   # tarjetas (editor, panel inferior)
ELEVADO = "#26262b"      # hover, insignias
LINEA_ACTUAL = "#222226"
BORDE = "#2c2c31"
TEXTO = "#e4e4e7"
TENUE = "#8b8b94"
MUY_TENUE = "#55555d"
ACENTO = "#6d8cff"
ACENTO_HOVER = "#8aa2ff"
SELECCION = "#2f3b63"
VERDE = "#4ade80"
ROJO = "#f87171"
AMARILLO = "#fbbf24"

# Colores de sintaxis (editor y tabla de tokens)
SINTAXIS = {
    lx.PALABRA_RESERVADA: "#7aa2f7",
    lx.OP_LOGICO: "#c099ff",
    lx.UNIDAD: "#5fd4c4",
    lx.ATRIBUTO: "#89ddff",
    lx.ENTERO: "#ffb86c",
    lx.REAL: "#ffb86c",
    lx.TEXTO: "#a6da95",
    lx.OP_RELACIONAL: "#c099ff",
    lx.OP_ARITMETICO: "#c099ff",
}
COMENTARIO = "#5c6370"

# Colores por tipo de nodo del arbol
NODOS = {
    "programa": TEXTO,
    "carpeta": "#5fd4c4",
    "regla": "#7aa2f7",
    "global": "#5fd4c4",
    "si": "#c099ff",
    "sinosi": "#c099ff",
    "bloque": TENUE,
    "condicion": "#89ddff",
    "accion": "#fbbf24",
    "logico": "#c099ff",
    "relacional": "#c099ff",
    "atributo": "#89ddff",
    "texto": "#a6da95",
    "numero": "#ffb86c",
    "id": TEXTO,
    "concat": "#c099ff",
    "error": ROJO,
}

ESCALA = 1.0
UI = "Segoe UI"
MONO = "Consolas"


def px(n):
    return int(round(n * ESCALA))


def aplicar_tema(root: tk.Tk):
    global ESCALA, MONO
    ESCALA = max(1.0, root.winfo_fpixels("1i") / 96)
    familias = set(tkfont.families(root))
    for f in ("Cascadia Mono", "Cascadia Code", "JetBrains Mono", "Consolas"):
        if f in familias:
            MONO = f
            break

    root.configure(bg=FONDO)
    root.option_add("*Menu.background", SUPERFICIE)
    root.option_add("*Menu.foreground", TEXTO)
    root.option_add("*Menu.activeBackground", SELECCION)
    root.option_add("*Menu.activeForeground", TEXTO)
    root.option_add("*Menu.relief", "flat")
    root.option_add("*Menu.borderWidth", 0)
    root.option_add("*Menu.font", (UI, 10))

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=SUPERFICIE, foreground=TEXTO, fieldbackground=SUPERFICIE,
                bordercolor=BORDE, darkcolor=SUPERFICIE, lightcolor=SUPERFICIE,
                troughcolor=SUPERFICIE, focuscolor=SUPERFICIE, selectbackground=SELECCION,
                selectforeground=TEXTO, insertcolor=TEXTO, font=(UI, 9))

    # Botones
    for nombre, bg, fg, hover in (("Ghost", FONDO, TENUE, ELEVADO),
                                  ("Tool", SUPERFICIE, TENUE, ELEVADO)):
        s.configure(f"{nombre}.TButton", background=bg, foreground=fg, bordercolor=bg,
                    lightcolor=bg, darkcolor=bg, relief="flat", borderwidth=0,
                    padding=(px(10), px(5)), font=(UI, 9), width=0)
        s.map(f"{nombre}.TButton", background=[("pressed", BORDE), ("active", hover)],
              foreground=[("active", TEXTO)], bordercolor=[("active", hover)],
              lightcolor=[("active", hover)], darkcolor=[("active", hover)])
    s.configure("Primario.TButton", background=ACENTO, foreground="#0b0d17", bordercolor=ACENTO,
                lightcolor=ACENTO, darkcolor=ACENTO, relief="flat", borderwidth=0,
                padding=(px(16), px(6)), font=(UI, 9, "bold"), width=0)
    s.map("Primario.TButton", background=[("active", ACENTO_HOVER)],
          bordercolor=[("active", ACENTO_HOVER)], lightcolor=[("active", ACENTO_HOVER)],
          darkcolor=[("active", ACENTO_HOVER)])

    s.configure("Ghost.TMenubutton", background=FONDO, foreground=TENUE, bordercolor=FONDO,
                lightcolor=FONDO, darkcolor=FONDO, relief="flat", borderwidth=0,
                arrowcolor=TENUE, padding=(px(10), px(5)), font=(UI, 9), width=0,
                arrowsize=px(5))
    s.map("Ghost.TMenubutton", background=[("active", ELEVADO)], foreground=[("active", TEXTO)],
          arrowcolor=[("active", TEXTO)])

    s.configure("Tool.TCheckbutton", background=SUPERFICIE, foreground=TENUE,
                indicatorbackground=SUPERFICIE, indicatorforeground=ACENTO,
                indicatorcolor=FONDO, upperbordercolor=BORDE, lowerbordercolor=BORDE,
                padding=(px(6), px(4)), font=(UI, 9))
    s.map("Tool.TCheckbutton", background=[("active", SUPERFICIE)],
          foreground=[("active", TEXTO)], indicatorcolor=[("selected", ACENTO)])

    # Tablas y arbol
    s.configure("Treeview", background=SUPERFICIE, fieldbackground=SUPERFICIE, foreground=TEXTO,
                bordercolor=SUPERFICIE, lightcolor=SUPERFICIE, darkcolor=SUPERFICIE,
                rowheight=px(26), font=(UI, 9), indent=px(22), borderwidth=0)
    s.map("Treeview", background=[("selected", SELECCION)], foreground=[("selected", TEXTO)])
    s.configure("Treeview.Heading", background=SUPERFICIE, foreground=MUY_TENUE,
                bordercolor=BORDE, lightcolor=SUPERFICIE, darkcolor=SUPERFICIE,
                relief="flat", padding=(px(8), px(5)), font=(UI, 8, "bold"))
    s.map("Treeview.Heading", background=[("active", SUPERFICIE)],
          foreground=[("active", TENUE)])
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])   # sin borde

    # Barras de desplazamiento finas
    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", background=ELEVADO, troughcolor=SUPERFICIE,
                    bordercolor=SUPERFICIE, lightcolor=ELEVADO, darkcolor=ELEVADO,
                    arrowcolor=SUPERFICIE, gripcount=0, arrowsize=px(10))
        s.map(f"{orient}.TScrollbar", background=[("active", "#3a3a41")])
    s.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    s.layout("Horizontal.TScrollbar", [("Horizontal.Scrollbar.trough", {"sticky": "we", "children": [
        ("Horizontal.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])

    s.configure("TPanedwindow", background=FONDO)
    s.configure("Sash", sashthickness=px(10), background=FONDO, lightcolor=FONDO,
                bordercolor=FONDO, gripcount=0)
    s.configure("TFrame", background=SUPERFICIE)
