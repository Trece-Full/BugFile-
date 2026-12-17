"""
Vista del arbol sintactico de BugFile.

1) construir_modelo(): convierte el AST del parser en un modelo de presentacion
   ordenado (Programa -> REGLA -> SI -> ENTONCES / SINO ...), con titulo,
   detalle legible y linea de cada nodo.
2) DiagramaArbol: dibuja ese modelo como un diagrama jerarquico de izquierda
   a derecha en un Canvas, con zoom, desplazamiento y clic -> linea.
"""
import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk, font as tkfont

import Tema as tm


# ---------------------------------------------------------------------------
# Modelo de presentacion
# ---------------------------------------------------------------------------
@dataclass
class PNodo:
    titulo: str
    detalle: str = ""
    tipo: str = ""
    linea: int = 0
    hijos: list = field(default_factory=list)
    abierto: bool = True          # desplegado por defecto en la vista de lista
    es_expresion: bool = False    # detalle interno (condicion / concatenacion)


def expr_txt(n) -> str:
    """Convierte una expresion del AST a texto legible: extension == "jpg" O ..."""
    if n.tipo in ("logico", "relacional", "concat"):
        return f"{expr_txt(n.hijos[0])} {n.valor} {expr_txt(n.hijos[1])}"
    if n.tipo == "texto":
        return f'"{n.valor}"'
    if n.tipo in ("atributo", "numero", "id"):
        return n.valor
    return "‹invalida›"


def _expr_arbol(n) -> PNodo:
    """Subarbol de una expresion (visible solo con la opcion 'Expresiones')."""
    if n.tipo == "logico":
        nombre = "disyunción" if n.valor == "O" else "conjunción"
        return PNodo(n.valor, nombre, "logico", n.linea,
                     [_expr_arbol(h) for h in n.hijos], es_expresion=True)
    if n.tipo == "relacional":
        return PNodo(n.valor, "comparación", "relacional", n.linea,
                     [_expr_arbol(h) for h in n.hijos], es_expresion=True)
    if n.tipo == "concat":
        return PNodo("+", "concatenación", "concat", n.linea,
                     [_expr_arbol(h) for h in n.hijos], es_expresion=True)
    nombres = {"atributo": "atributo", "texto": "texto", "numero": "número", "id": "identificador"}
    valor = f'"{n.valor}"' if n.tipo == "texto" else n.valor
    return PNodo(valor or "‹invalida›", nombres.get(n.tipo, "error"), n.tipo or "error",
                 n.linea, es_expresion=True)


def _contar(n):
    return f"{n} sentencia" + ("" if n == 1 else "s")


def _si(n, titulo="SI") -> PNodo:
    cond = n.hijos[0].hijos[0]
    entonces = n.hijos[1]
    hijos = [
        PNodo("Condición", expr_txt(cond), "condicion", n.linea, [_expr_arbol(cond)],
              es_expresion=True),
        PNodo("ENTONCES", _contar(len(entonces.hijos)), "bloque", entonces.linea,
              [_sentencia(s) for s in entonces.hijos]),
    ]
    if len(n.hijos) > 2:
        sino = n.hijos[2]
        if sino.tipo == "sinosi":
            hijos.append(_si(sino.hijos[0], "SINO SI"))
        else:
            hijos.append(PNodo("SINO", _contar(len(sino.hijos)), "bloque", sino.linea,
                               [_sentencia(s) for s in sino.hijos]))
    return PNodo(titulo, expr_txt(cond), "si" if titulo == "SI" else "sinosi", n.linea, hijos)


def _sentencia(n) -> PNodo:
    if n.tipo == "si":
        return _si(n)
    if n.tipo == "accion":
        if not n.hijos:
            return PNodo(n.valor, "", "accion", n.linea)
        arg = n.hijos[0]
        sub = [_expr_arbol(arg)] if arg.tipo == "concat" else []
        opciones = "".join(f"  {h.valor}" for h in n.hijos[1:])      # SIN_SOBRESCRIBIR
        return PNodo(n.valor, expr_txt(arg) + opciones, "accion", n.linea, sub)
    if n.tipo == "error":
        return PNodo("SINO sin SI", _contar(len(n.hijos)), "error", n.linea,
                     [_sentencia(s) for s in n.hijos])
    return PNodo(n.etiqueta, "", n.tipo, n.linea)


def construir_modelo(ast) -> PNodo:
    hijos = []
    for h in ast.hijos:
        if h.tipo == "carpeta":
            hijos.append(PNodo("CARPETA", h.valor, "carpeta", h.linea))
        elif h.tipo == "global":
            detalle = expr_txt(h.hijos[0]) if h.hijos else ""
            hijos.append(PNodo(h.valor, detalle, "global", h.linea))
        elif h.tipo == "regla":
            cuerpo = h.hijos[0]
            hijos.append(PNodo("REGLA", h.valor, "regla", h.linea,
                               [_sentencia(s) for s in cuerpo.hijos]))
    n_reglas = sum(1 for h in hijos if h.tipo == "regla")
    return PNodo("Programa", f"{n_reglas} regla" + ("" if n_reglas == 1 else "s"),
                 "programa", 1, hijos)


# ---------------------------------------------------------------------------
# Diagrama grafico (de izquierda a derecha)
# ---------------------------------------------------------------------------
class DiagramaArbol(tk.Frame):
    MARGEN = 24      # margen exterior
    SEP_X = 46       # separacion horizontal entre niveles
    SEP_Y = 10       # separacion vertical entre hojas
    MAX_DET = 48     # caracteres maximos del detalle

    def __init__(self, padre, al_seleccionar=None):
        super().__init__(padre, bg=tm.SUPERFICIE)
        self.al_seleccionar = al_seleccionar
        self.zoom = 1.0
        self.modelo = None
        self.expresiones = False

        self.canvas = tk.Canvas(self, bg=tm.SUPERFICIE, highlightthickness=0, bd=0)
        sy = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.canvas.yview)
        sx = ttk.Scrollbar(self, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        c = self.canvas
        c.bind("<ButtonPress-1>", lambda e: c.scan_mark(e.x, e.y))
        c.bind("<B1-Motion>", lambda e: c.scan_dragto(e.x, e.y, gain=1))
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        c.bind("<Shift-MouseWheel>", lambda e: c.xview_scroll(-1 if e.delta > 0 else 1, "units"))
        c.bind("<Control-MouseWheel>", lambda e: self.cambiar_zoom(1.1 if e.delta > 0 else 1 / 1.1))

    # -- API ---------------------------------------------------------------
    def mostrar(self, modelo, expresiones=None):
        self.modelo = modelo
        if expresiones is not None:
            self.expresiones = expresiones
        self._dibujar()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def limpiar(self):
        self.modelo = None
        self.canvas.delete("all")

    def cambiar_zoom(self, factor):
        self.zoom = min(1.8, max(0.5, self.zoom * factor))
        self._dibujar()

    def ajustar(self):
        """Ajusta el zoom para que el diagrama quepa a lo ancho del panel."""
        if not self.modelo:
            return
        self.zoom = 1.0
        self._dibujar()
        x1, y1, x2, y2 = self.canvas.bbox("all")
        disp = max(self.canvas.winfo_width() - tm.px(2 * self.MARGEN), 200)
        self.zoom = min(1.3, max(0.5, disp / max(x2 - x1, 1)))
        self._dibujar()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    # -- medidas -----------------------------------------------------------
    def s(self, v):
        return v * self.zoom * tm.ESCALA

    def _hijos(self, n):
        return n.hijos if self.expresiones else [h for h in n.hijos if not h.es_expresion]

    def _preparar(self):
        z = self.zoom * tm.ESCALA
        self.f_tit = tkfont.Font(family=tm.UI, size=-max(8, round(13 * z)), weight="bold")
        self.f_det = tkfont.Font(family=tm.MONO, size=-max(7, round(12 * z)))
        self.alto_tit = self.f_tit.metrics("linespace")
        self.alto_det = self.f_det.metrics("linespace")

    def _medir(self, n, nivel, anchos):
        det = n.detalle if len(n.detalle) <= self.MAX_DET else n.detalle[:self.MAX_DET - 1] + "…"
        n._det = det
        w = self.f_tit.measure(n.titulo)
        if det:
            w = max(w, self.f_det.measure(det))
        n._w = w + self.s(32)
        n._h = self.s(14) + self.alto_tit + ((self.s(2) + self.alto_det) if det else 0)
        n._nivel = nivel
        anchos[nivel] = max(anchos.get(nivel, 0), n._w)
        for h in self._hijos(n):
            self._medir(h, nivel + 1, anchos)

    def _colocar(self, n):
        hijos = self._hijos(n)
        n._x = self.col_x[n._nivel]
        if not hijos:
            n._cy = self.cursor + n._h / 2
            self.cursor += n._h + self.s(self.SEP_Y)
        else:
            for h in hijos:
                self._colocar(h)
            n._cy = (hijos[0]._cy + hijos[-1]._cy) / 2
        if n.tipo in ("regla", "carpeta", "global"):
            self.cursor += self.s(14)          # aire extra entre reglas

    # -- dibujo ------------------------------------------------------------
    def _dibujar(self):
        c = self.canvas
        c.delete("all")
        if not self.modelo:
            return
        self._preparar()
        anchos = {}
        self._medir(self.modelo, 0, anchos)
        self.anchos, self.col_x, x = anchos, {}, self.s(self.MARGEN)
        for nivel in sorted(anchos):
            self.col_x[nivel] = x
            x += anchos[nivel] + self.s(self.SEP_X)
        self.cursor = self.s(self.MARGEN)
        self._colocar(self.modelo)
        self._conectores(self.modelo)
        self._nodos(self.modelo)
        _, _, x2, y2 = c.bbox("all")
        m = self.s(self.MARGEN)
        c.configure(scrollregion=(0, 0, x2 + m, y2 + m))

    def _conectores(self, n):
        hijos = self._hijos(n)
        if not hijos:
            return
        color, grosor = "#3a3a42", max(1, round(self.s(1.4)))
        x_medio = self.col_x[n._nivel] + self.anchos[n._nivel] + self.s(self.SEP_X) / 2
        r = self.s(7)
        self.canvas.create_line(n._x + n._w, n._cy, x_medio, n._cy, fill=color, width=grosor)
        for h in hijos:
            if abs(h._cy - n._cy) < 1:
                self.canvas.create_line(x_medio, h._cy, h._x, h._cy, fill=color, width=grosor)
            else:
                # codo redondeado: baja/sube por la columna media y entra al hijo
                sentido = 1 if h._cy > n._cy else -1
                self.canvas.create_line(x_medio, n._cy, x_medio, h._cy - sentido * r,
                                        x_medio, h._cy, x_medio + r, h._cy, h._x, h._cy,
                                        fill=color, width=grosor, smooth=True, splinesteps=8)
            self._conectores(h)

    def _rect_redondo(self, x1, y1, x2, y2, r, **kw):
        p = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
             x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(p, smooth=True, **kw)

    def _nodos(self, n):
        c = self.canvas
        color = tm.NODOS.get(n.tipo, tm.TEXTO)
        x1, x2 = n._x, n._x + n._w
        y1, y2 = n._cy - n._h / 2, n._cy + n._h / 2
        tag = f"n{id(n)}"
        fondo = tm.ELEVADO if not n.es_expresion else "#202024"
        self._rect_redondo(x1, y1, x2, y2, self.s(7), fill=fondo, outline=tm.BORDE,
                           width=1, tags=(tag,))
        # franja de color a la izquierda segun el tipo de nodo
        self._rect_redondo(x1 + 1, y1 + self.s(5), x1 + self.s(4), y2 - self.s(5), self.s(1.5),
                           fill=color, outline="", tags=(tag,))
        tx, ty = x1 + self.s(16), y1 + self.s(7)
        c.create_text(tx, ty, text=n.titulo, anchor="nw", fill=color, font=self.f_tit, tags=(tag,))
        if n._det:
            c.create_text(tx, ty + self.alto_tit + self.s(2), text=n._det, anchor="nw",
                          fill=tm.TENUE, font=self.f_det, tags=(tag,))

        c.tag_bind(tag, "<Enter>", lambda e: c.configure(cursor="hand2"))
        c.tag_bind(tag, "<Leave>", lambda e: c.configure(cursor=""))
        c.tag_bind(tag, "<Button-1>",
                   lambda e, nodo=n: self.al_seleccionar and self.al_seleccionar(nodo.linea))
        for h in self._hijos(n):
            self._nodos(h)
