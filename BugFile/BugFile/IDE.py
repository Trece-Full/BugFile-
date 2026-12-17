import os
import sys
import datetime


def _log(msg):
    """Registro de arranque (arranque.log) para diagnosticar si la ventana no aparece."""
    try:
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arranque.log")
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now():%H:%M:%S}] {msg}\n")
    except Exception:
        pass


_log(f"python iniciado: {sys.executable}")

import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import Lexer as lx
import Errores as err
import Tema as tm
from Parser import Parser, separar_cascada
from Arbol import construir_modelo, DiagramaArbol
from Simbolos import TipoSimbolo

# color de cada categoria en la tabla de simbolos
COLOR_SIMBOLO = {
    TipoSimbolo.CARPETA_ORIGEN: "#e6e6e6",
    TipoSimbolo.REGLA: "#c099ff",
    TipoSimbolo.CRITERIO: "#fcd34d",
    TipoSimbolo.CARPETA_DESTINO: "#a6da95",
    TipoSimbolo.ARCHIVO_COMPRIMIDO: "#ffb86c",
    TipoSimbolo.NOMBRE_NUEVO: "#89ddff",
    TipoSimbolo.IDENTIFICADOR: "#fca5a5",
    TipoSimbolo.CARPETA_EXCLUIDA: "#5fd4c4",
}

CARPETA = os.path.dirname(os.path.abspath(__file__))
px = tm.px

TEXTO_VACIO_AST = "Pulsa  Analizar  (F5) para construir el AST"
TEXTO_AST_CON_ERRORES = ("El AST no se genera porque el programa tiene errores.\n"
                         "Corrígelos y pulsa  Analizar  (F5).")


def tarjeta(padre):
    return tk.Frame(padre, bg=tm.SUPERFICIE, highlightthickness=1,
                    highlightbackground=tm.BORDE, highlightcolor=tm.BORDE)


def separador_h(padre):
    return tk.Frame(padre, bg=tm.BORDE, height=1)


class BugFileIDE:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.ruta_actual = None
        self.texto_guardado = ""
        self.modelo = None
        self.vista_arbol = "lista"
        self.ver_expresiones = tk.BooleanVar(value=False)
        self.vivos = []              # errores detectados mientras se escribe
        self._err_lex_vivos = []
        self._job_sintaxis = None
        self._texto_previo = None
        self._estado_base = ""
        self._tip = None

        ancho = min(px(1180), int(root.winfo_screenwidth() * 0.9))
        alto = min(px(820), int(root.winfo_screenheight() * 0.86))
        root.geometry(f"{ancho}x{alto}")
        root.minsize(px(820), px(560))

        self._encabezado()
        self._barra_estado()
        self._cuerpo()

        root.bind("<F5>", lambda e: self.analizar())
        root.bind("<Control-o>", lambda e: self.abrir())
        root.bind("<Control-s>", lambda e: self.guardar())
        root.bind("<Control-n>", lambda e: self.nuevo())

        self.cargar_archivo(os.path.join(CARPETA, "prueba.bf"))

    # ================================================================ UI
    def _encabezado(self):
        h = tk.Frame(self.root, bg=tm.FONDO)
        h.pack(side=tk.TOP, fill=tk.X, padx=px(16), pady=(px(12), px(10)))

        tk.Label(h, text="◆", bg=tm.FONDO, fg=tm.ACENTO, font=(tm.UI, 13)).pack(side=tk.LEFT)
        tk.Label(h, text="BugFile", bg=tm.FONDO, fg=tm.TEXTO,
                 font=(tm.UI, 12, "bold")).pack(side=tk.LEFT, padx=(px(6), 0))
        tk.Label(h, text="analizador léxico y sintáctico", bg=tm.FONDO, fg=tm.MUY_TENUE,
                 font=(tm.UI, 9)).pack(side=tk.LEFT, padx=(px(10), px(16)), pady=(px(3), 0))
        tk.Frame(h, bg=tm.BORDE, width=1, height=px(20)).pack(side=tk.LEFT, padx=(0, px(10)))

        for texto, cmd in (("Nuevo", self.nuevo), ("Abrir", self.abrir), ("Guardar", self.guardar)):
            ttk.Button(h, text=texto, style="Ghost.TButton", command=cmd,
                       takefocus=0).pack(side=tk.LEFT, padx=1)

        mb = ttk.Menubutton(h, text="Ejemplos", style="Ghost.TMenubutton", takefocus=0)
        menu = tk.Menu(mb, tearoff=0)
        menu.add_command(label="  Programa válido (prueba.bf)",
                         command=lambda: self.cargar_archivo(os.path.join(CARPETA, "prueba.bf")))
        menu.add_command(label="  Funciones nuevas (prueba_nuevas.bf)",
                         command=lambda: self.cargar_archivo(os.path.join(CARPETA, "prueba_nuevas.bf")))
        menu.add_command(label="  Programa con errores (prueba_errores.bf)",
                         command=lambda: self.cargar_archivo(os.path.join(CARPETA, "prueba_errores.bf")))
        menu.add_command(label="  Programa con errores léxicos (prueba_errores_lexicos.bf)",
                         command=lambda: self.cargar_archivo(os.path.join(CARPETA, "prueba_errores_lexicos.bf")))
        mb["menu"] = menu
        mb.pack(side=tk.LEFT, padx=1)

        ttk.Button(h, text="▶  Analizar", style="Primario.TButton", command=self.analizar,
                   takefocus=0).pack(side=tk.RIGHT)
        self.pildora = tk.Label(h, bg=tm.ELEVADO, fg=tm.TENUE, font=(tm.UI, 9),
                                padx=px(12), pady=px(4))
        self.pildora.pack(side=tk.RIGHT, padx=(0, px(10)))
        self._pildora("pendiente")

    def _barra_estado(self):
        b = tk.Frame(self.root, bg=tm.FONDO)
        b.pack(side=tk.BOTTOM, fill=tk.X, padx=px(18), pady=(0, px(6)))
        self.lbl_estado = tk.Label(b, bg=tm.FONDO, fg=tm.MUY_TENUE, font=(tm.UI, 8), anchor=tk.W)
        self.lbl_estado.pack(side=tk.LEFT)
        tk.Label(b, text="F5 analizar   ·   Ctrl+S guardar   ·   UTF-8", bg=tm.FONDO,
                 fg=tm.MUY_TENUE, font=(tm.UI, 8)).pack(side=tk.RIGHT)

    def _cuerpo(self):
        self.pan = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
        self.pan.pack(fill=tk.BOTH, expand=True, padx=px(16), pady=(0, px(6)))
        self.pan.add(self._tarjeta_editor(), weight=3)
        self.pan.add(self._tarjeta_resultados(), weight=2)
        self._divisor_listo = False
        self.pan.bind("<Configure>", self._colocar_divisor)

    def _colocar_divisor(self, e):
        if not self._divisor_listo and e.height > 200:
            self._divisor_listo = True
            self.pan.after_idle(lambda: self.pan.sashpos(0, int(e.height * 0.56)))

    # ------------------------------------------------------------ editor
    def _tarjeta_editor(self):
        card = tarjeta(self.pan)
        cab = tk.Frame(card, bg=tm.SUPERFICIE)
        cab.pack(fill=tk.X, padx=px(14), pady=px(8))
        self.lbl_archivo = tk.Label(cab, bg=tm.SUPERFICIE, fg=tm.TEXTO, font=(tm.UI, 9, "bold"))
        self.lbl_archivo.pack(side=tk.LEFT)
        self.lbl_modificado = tk.Label(cab, text="", bg=tm.SUPERFICIE, fg=tm.AMARILLO, font=(tm.UI, 9))
        self.lbl_modificado.pack(side=tk.LEFT, padx=(px(6), 0))
        self.lbl_cursor = tk.Label(cab, bg=tm.SUPERFICIE, fg=tm.MUY_TENUE, font=(tm.UI, 8))
        self.lbl_cursor.pack(side=tk.RIGHT)
        self.lbl_vivo = tk.Label(cab, text="", bg=tm.SUPERFICIE, fg=tm.MUY_TENUE, font=(tm.UI, 8))
        self.lbl_vivo.pack(side=tk.RIGHT, padx=(0, px(14)))
        separador_h(card).pack(fill=tk.X)

        area = tk.Frame(card, bg=tm.SUPERFICIE)
        area.pack(fill=tk.BOTH, expand=True)
        fuente = (tm.MONO, 11)
        self.gutter = tk.Text(area, width=4, padx=px(10), pady=px(8), takefocus=0, bd=0,
                              highlightthickness=0, bg=tm.SUPERFICIE, fg=tm.MUY_TENUE,
                              font=fuente, state=tk.DISABLED, cursor="arrow", spacing1=px(2))
        self.gutter.pack(side=tk.LEFT, fill=tk.Y)
        self.gutter.tag_configure("der", justify=tk.RIGHT)
        self.gutter.tag_configure("actual", foreground=tm.TEXTO)
        self.gutter.tag_configure("error", foreground=tm.ROJO)

        scroll = ttk.Scrollbar(area, command=self._scroll_ambos)
        scroll.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, px(2)), pady=px(2))
        self.editor = tk.Text(
            area, wrap=tk.NONE, undo=True, font=fuente, bd=0, highlightthickness=0,
            padx=px(8), pady=px(8), bg=tm.SUPERFICIE, fg=tm.TEXTO, spacing1=px(2),
            insertbackground=tm.ACENTO, insertwidth=px(2), selectbackground=tm.SELECCION,
            selectforeground=tm.TEXTO, inactiveselectbackground=tm.SELECCION,
            yscrollcommand=lambda a, b: (scroll.set(a, b), self.gutter.yview_moveto(a)))
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        for tipo, color in tm.SINTAXIS.items():
            f = (tm.MONO, 11, "bold") if tipo == lx.PALABRA_RESERVADA else fuente
            self.editor.tag_configure(tipo, foreground=color, font=f)
        self.editor.tag_configure("COMENTARIO", foreground=tm.COMENTARIO, font=(tm.MONO, 11, "italic"))
        self.editor.tag_configure("linea_actual", background=tm.LINEA_ACTUAL)
        self.editor.tag_configure("linea_error", background="#35191c")
        self.editor.tag_configure("tok_error", underline=True, foreground=tm.ROJO)
        self.editor.tag_configure("foco", background=tm.SELECCION)
        # Errores en tiempo real: lexicos en amarillo, sintacticos en rojo
        self.editor.tag_configure("vivo_lex", foreground=tm.AMARILLO, background="#3a2f14",
                                  underline=True, underlinefg=tm.AMARILLO)
        self.editor.tag_configure("vivo_sin", background="#3a1d20",
                                  underline=True, underlinefg=tm.ROJO)
        self.gutter.tag_configure("g_lex", foreground=tm.AMARILLO)
        self.gutter.tag_configure("g_sin", foreground=tm.ROJO)
        self.editor.tag_lower("linea_actual")
        self.editor.tag_raise("tok_error")
        self.editor.tag_raise("vivo_sin")
        self.editor.tag_raise("vivo_lex")
        self.editor.tag_raise("sel")

        self.editor.bind("<KeyRelease>", lambda e: self._despues_de_editar())
        self.editor.bind("<ButtonRelease-1>", lambda e: self._cursor_movido())
        self.editor.bind("<Motion>", self._tip_mover)
        self.editor.bind("<Leave>", lambda e: self._tip_ocultar())
        self.editor.bind("<Tab>", lambda e: (self.editor.insert(tk.INSERT, "    "), "break")[1])
        self.editor.bind("<Return>", self._enter)
        self.gutter.bind("<MouseWheel>", lambda e: self.editor.event_generate(
            "<MouseWheel>", delta=e.delta))
        return card

    # ------------------------------------------------------- resultados
    def _tarjeta_resultados(self):
        card = tarjeta(self.pan)
        barra = tk.Frame(card, bg=tm.SUPERFICIE)
        barra.pack(fill=tk.X, padx=px(8))
        separador_h(card).pack(fill=tk.X)
        self.contenido = tk.Frame(card, bg=tm.SUPERFICIE)
        self.contenido.pack(fill=tk.BOTH, expand=True)

        self.herramientas = tk.Frame(barra, bg=tm.SUPERFICIE)
        self.herramientas.pack(side=tk.RIGHT, padx=px(4))

        self.pestanas = {}
        for clave, titulo in (("problemas", "Problemas"), ("lexicos", "Errores léxicos"),
                              ("sintacticos", "Errores sintácticos"),
                              ("arbol", "AST"), ("simbolos", "Símbolos"),
                              ("tokens", "Tokens")):
            self._crear_pestana(barra, clave, titulo)

        self._panel_problemas()
        self.paneles_err = {}
        self._panel_errores("lexicos", "léxicos", err.CATALOGO_LEXICO, "#fcd34d")
        self._panel_errores("sintacticos", "sintácticos", err.CATALOGO_SINTACTICO, "#fca5a5")
        self._panel_arbol()
        self._panel_simbolos()
        self._panel_tokens()
        self.seleccionar_pestana("arbol")
        return card

    def _crear_pestana(self, barra, clave, titulo):
        f = tk.Frame(barra, bg=tm.SUPERFICIE, cursor="hand2")
        f.pack(side=tk.LEFT, padx=(px(4), px(8)))
        fila = tk.Frame(f, bg=tm.SUPERFICIE)
        fila.pack(padx=px(6), pady=(px(9), px(7)))
        lbl = tk.Label(fila, text=titulo, bg=tm.SUPERFICIE, fg=tm.TENUE, font=(tm.UI, 9))
        lbl.pack(side=tk.LEFT)
        insignia = tk.Label(fila, text="", bg=tm.SUPERFICIE, fg=tm.TENUE, font=(tm.UI, 8),
                            padx=px(6))
        insignia.pack(side=tk.LEFT, padx=(px(6), 0))
        raya = tk.Frame(f, bg=tm.SUPERFICIE, height=px(2))
        raya.pack(fill=tk.X, side=tk.BOTTOM)
        for w in (f, fila, lbl, insignia):
            w.bind("<Button-1>", lambda e, c=clave: self.seleccionar_pestana(c))
        panel = tk.Frame(self.contenido, bg=tm.SUPERFICIE)
        self.pestanas[clave] = dict(lbl=lbl, insignia=insignia, raya=raya, panel=panel,
                                    herramientas=None)

    def _insignia(self, clave, texto, color=None):
        ins = self.pestanas[clave]["insignia"]
        if texto == "":
            ins.config(text="", bg=tm.SUPERFICIE)
        else:
            ins.config(text=texto, bg=tm.ELEVADO, fg=color or tm.TENUE)

    def seleccionar_pestana(self, clave):
        for c, p in self.pestanas.items():
            activo = c == clave
            p["lbl"].config(fg=tm.TEXTO if activo else tm.TENUE,
                            font=(tm.UI, 9, "bold") if activo else (tm.UI, 9))
            p["raya"].config(bg=tm.ACENTO if activo else tm.SUPERFICIE)
            p["panel"].pack_forget()
            if p["herramientas"]:
                p["herramientas"].pack_forget()
        p = self.pestanas[clave]
        p["panel"].pack(fill=tk.BOTH, expand=True)
        if p["herramientas"]:
            p["herramientas"].pack(side=tk.RIGHT)
        self.pestana_actual = clave

    def _vacio(self, padre, texto):
        lbl = tk.Label(padre, text=texto, bg=tm.SUPERFICIE, fg=tm.MUY_TENUE, font=(tm.UI, 10),
                       justify=tk.CENTER)
        lbl.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        return lbl

    def _tabla(self, padre, columnas):
        """columnas: lista de (id, titulo, ancho, estirar)"""
        marco = tk.Frame(padre, bg=tm.SUPERFICIE)
        marco.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=(px(4), px(6)))
        t = ttk.Treeview(marco, columns=[c[0] for c in columnas], show="headings")
        for cid, tit, ancho, estirar in columnas:
            t.heading(cid, text=tit.upper(), anchor=tk.W)
            t.column(cid, width=px(ancho), minwidth=px(30), anchor=tk.W, stretch=estirar)
        s = ttk.Scrollbar(marco, command=t.yview)
        t.configure(yscrollcommand=s.set)
        s.pack(side=tk.RIGHT, fill=tk.Y)
        t.pack(fill=tk.BOTH, expand=True)
        return t

    def _panel_problemas(self):
        panel = self.pestanas["problemas"]["panel"]
        self.tabla_err = self._tabla(panel, [("icono", "", 34, False), ("ubic", "Ubicación", 110, False),
                                             ("tipo", "Tipo", 130, False),
                                             ("desc", "Descripción", 460, True),
                                             ("enc", "Encontrado", 160, False)])
        self.tabla_err.tag_configure("sin", foreground="#fca5a5")
        self.tabla_err.tag_configure("lex", foreground="#fcd34d")
        self.tabla_err.bind("<<TreeviewSelect>>", self._ir_a_error)
        self.vacio_err = self._vacio(panel, "Pulsa  Analizar  (F5) para revisar el programa")

    def _panel_errores(self, clave, nombre, catalogo, color):
        """Catalogo completo de errores (siempre visible) + errores encontrados."""
        panel = self.pestanas[clave]["panel"]

        tk.Label(panel, text=f"CATÁLOGO DE ERRORES {nombre.upper()}", bg=tm.SUPERFICIE, fg=tm.TENUE,
                 font=(tm.UI, 8, "bold")).pack(anchor=tk.W, padx=px(10), pady=(px(6), 0))
        arriba = tk.Frame(panel, bg=tm.SUPERFICIE, height=px(250))
        arriba.pack(fill=tk.X)
        arriba.pack_propagate(False)
        cat = self._tabla(arriba, [("cod", "Código", 70, False),
                                   ("nombre", "Error", 230, False),
                                   ("desc", "Descripción", 380, True),
                                   ("ej", "Ejemplo", 220, False),
                                   ("corr", "Cómo corregir", 380, True),
                                   ("veces", "Detectados", 90, False)])
        cat.tag_configure("activo", foreground=color)
        filas = {}
        for t in catalogo:
            filas[t.codigo] = cat.insert("", tk.END, values=(t.codigo, t.nombre, t.descripcion,
                                                             t.ejemplo, t.corregir, "—"))

        tk.Label(panel, text="ERRORES ENCONTRADOS", bg=tm.SUPERFICIE, fg=tm.TENUE,
                 font=(tm.UI, 8, "bold")).pack(anchor=tk.W, padx=px(10), pady=(px(4), 0))
        abajo = tk.Frame(panel, bg=tm.SUPERFICIE)
        abajo.pack(fill=tk.BOTH, expand=True)
        lista = self._tabla(abajo, [("n", "#", 50, False), ("cod", "Código", 70, False),
                                    ("ubic", "Ubicación", 110, False),
                                    ("desc", "Descripción", 360, True),
                                    ("lexema", "Encontrado", 140, False),
                                    ("sug", "💡 Recomendación", 380, True)])
        lista.tag_configure("err", foreground=color)
        lista.tag_configure("par", background="#202024")
        lista.bind("<<TreeviewSelect>>", lambda e, t=lista: self._ir_a_fila(t))
        texto_vacio = f"Pulsa  Analizar  (F5) para buscar errores {nombre}"
        vacio = self._vacio(abajo, texto_vacio)
        self.paneles_err[clave] = dict(cat=cat, filas=filas, lista=lista, vacio=vacio,
                                       catalogo=catalogo, color=color, nombre=nombre,
                                       texto_vacio=texto_vacio)

    def _limpiar_panel_errores(self, clave):
        p = self.paneles_err[clave]
        p["lista"].delete(*p["lista"].get_children())
        for t in p["catalogo"]:
            p["cat"].set(p["filas"][t.codigo], "veces", "—")
            p["cat"].item(p["filas"][t.codigo], tags=())
        p["vacio"].config(text=p["texto_vacio"], fg=tm.MUY_TENUE)
        p["vacio"].place(relx=0.5, rely=0.5, anchor=tk.CENTER)

    def _llenar_panel_errores(self, clave, filas):
        """filas: lista de (codigo, linea, columna, mensaje, encontrado, sugerencia)"""
        p = self.paneles_err[clave]
        for i, (cod, lin, col, msg, enc, sug) in enumerate(filas, start=1):
            tags = ("err", "par") if i % 2 == 0 else ("err",)
            p["lista"].insert("", tk.END, values=(i, cod, f"Ln {lin}, Col {col}",
                                                  msg[0].upper() + msg[1:], enc, sug), tags=tags)
        for t in p["catalogo"]:
            n = sum(1 for f in filas if f[0] == t.codigo)
            p["cat"].set(p["filas"][t.codigo], "veces", str(n))
            p["cat"].item(p["filas"][t.codigo], tags=("activo",) if n else ())
        if filas:
            p["vacio"].place_forget()
            self._insignia(clave, str(len(filas)), p["color"])
        else:
            p["vacio"].config(text=f"✓  Sin errores {p['nombre']}", fg=tm.VERDE)

    def _panel_simbolos(self):
        """Tabla de simbolos: Nombre, Categoria, Linea, Usos, Valor (coloreada por categoria)."""
        panel = self.pestanas["simbolos"]["panel"]
        self.tabla_sim = self._tabla(panel, [("nombre", "Nombre", 260, False),
                                             ("cat", "Categoría", 200, False),
                                             ("linea", "Línea", 70, False),
                                             ("usos", "Usos", 70, False),
                                             ("valor", "Valor", 420, True)])
        for tipo, color in COLOR_SIMBOLO.items():
            self.tabla_sim.tag_configure(tipo.name, foreground=color)
        self.tabla_sim.tag_configure("par", background="#202024")
        self.tabla_sim.bind("<<TreeviewSelect>>", self._ir_a_simbolo)
        self.vacio_sim = self._vacio(panel, "La tabla de símbolos aparecerá aquí después de analizar")

    def _ir_a_simbolo(self, _=None):
        sel = self.tabla_sim.selection()
        if sel:
            linea = self.tabla_sim.item(sel[0], "values")[2]
            if str(linea).isdigit():
                self.ir_a_linea(int(linea))

    def _panel_tokens(self):
        panel = self.pestanas["tokens"]["panel"]
        self.tabla_tok = self._tabla(panel, [("n", "#", 50, False), ("tipo", "Token", 190, False),
                                             ("lexema", "Lexema", 300, True),
                                             ("linea", "Línea", 70, False), ("col", "Columna", 80, False)])
        for tipo, color in tm.SINTAXIS.items():
            self.tabla_tok.tag_configure(tipo, foreground=color)
        self.tabla_tok.tag_configure("par", background="#202024")
        self.tabla_tok.bind("<<TreeviewSelect>>", self._marcar_token)
        self.vacio_tok = self._vacio(panel, "Los tokens aparecerán aquí después de analizar")

    def _panel_arbol(self):
        p = self.pestanas["arbol"]
        panel = p["panel"]

        # --- herramientas (derecha de la barra de pestañas)
        h = tk.Frame(self.herramientas, bg=tm.SUPERFICIE)
        p["herramientas"] = h
        seg = tk.Frame(h, bg=tm.ELEVADO, padx=px(2), pady=px(2))
        seg.pack(side=tk.LEFT, padx=(0, px(10)))
        self.seg = {}
        for clave, texto in (("lista", "Lista"), ("diagrama", "Diagrama")):
            l = tk.Label(seg, text=texto, bg=tm.ELEVADO, fg=tm.TENUE, font=(tm.UI, 8),
                         padx=px(10), pady=px(2), cursor="hand2")
            l.pack(side=tk.LEFT)
            l.bind("<Button-1>", lambda e, c=clave: self.cambiar_vista_arbol(c))
            self.seg[clave] = l

        ttk.Checkbutton(h, text="Expresiones", style="Tool.TCheckbutton", takefocus=0,
                        variable=self.ver_expresiones, command=self._refrescar_arbol
                        ).pack(side=tk.LEFT, padx=(0, px(6)))
        self.herr_lista = tk.Frame(h, bg=tm.SUPERFICIE)
        ttk.Button(self.herr_lista, text="Expandir", style="Tool.TButton", takefocus=0,
                   command=lambda: self._expandir(True)).pack(side=tk.LEFT)
        ttk.Button(self.herr_lista, text="Contraer", style="Tool.TButton", takefocus=0,
                   command=lambda: self._expandir(False)).pack(side=tk.LEFT)
        self.herr_diag = tk.Frame(h, bg=tm.SUPERFICIE)
        ttk.Button(self.herr_diag, text="−", width=2, style="Tool.TButton", takefocus=0,
                   command=lambda: self.diagrama.cambiar_zoom(1 / 1.2)).pack(side=tk.LEFT)
        ttk.Button(self.herr_diag, text="+", width=2, style="Tool.TButton", takefocus=0,
                   command=lambda: self.diagrama.cambiar_zoom(1.2)).pack(side=tk.LEFT)
        ttk.Button(self.herr_diag, text="Ajustar", style="Tool.TButton", takefocus=0,
                   command=lambda: self.diagrama.ajustar()).pack(side=tk.LEFT)

        # --- vista lista (jerarquica con columnas)
        self.marco_lista = tk.Frame(panel, bg=tm.SUPERFICIE)
        self.arbol = ttk.Treeview(self.marco_lista, columns=("detalle", "linea"),
                                  show=("tree", "headings"))
        self.arbol.heading("#0", text="ELEMENTO", anchor=tk.W)
        self.arbol.heading("detalle", text="DETALLE", anchor=tk.W)
        self.arbol.heading("linea", text="LÍNEA", anchor=tk.E)
        self.arbol.column("#0", width=px(300), minwidth=px(160), stretch=False)
        self.arbol.column("detalle", width=px(480), stretch=True)
        self.arbol.column("linea", width=px(70), stretch=False, anchor=tk.E)
        for tipo, color in tm.NODOS.items():
            self.arbol.tag_configure(tipo, foreground=color)
        self.arbol.tag_configure("regla", foreground=tm.NODOS["regla"], font=(tm.UI, 9, "bold"))
        self.arbol.tag_configure("programa", foreground=tm.TEXTO, font=(tm.UI, 9, "bold"))
        self.arbol.tag_configure("expr", font=(tm.MONO, 9))
        s = ttk.Scrollbar(self.marco_lista, command=self.arbol.yview)
        self.arbol.configure(yscrollcommand=s.set)
        s.pack(side=tk.RIGHT, fill=tk.Y)
        self.arbol.pack(fill=tk.BOTH, expand=True)
        self.arbol.bind("<<TreeviewSelect>>", self._nodo_lista)

        # --- vista diagrama
        self.diagrama = DiagramaArbol(panel, al_seleccionar=self.ir_a_linea)

        self.vacio_arbol = self._vacio(panel, TEXTO_VACIO_AST)
        self.cambiar_vista_arbol("lista")

    # ============================================================ editor
    def _scroll_ambos(self, *args):
        self.editor.yview(*args)
        self.gutter.yview(*args)

    def _texto(self):
        return self.editor.get("1.0", "end-1c")

    def _enter(self, _):
        linea = self.editor.get("insert linestart", "insert")
        sangria = re.match(r"[ \t]*", linea).group()
        if linea.rstrip().endswith("{"):
            sangria += "    "
        self.editor.insert(tk.INSERT, "\n" + sangria)
        self.editor.see(tk.INSERT)
        self._despues_de_editar()
        return "break"

    def _despues_de_editar(self):
        texto = self._texto()
        if self._texto_previo is not None and texto != self._texto_previo:
            # las marcas del ultimo "Analizar" ya no corresponden al texto
            for tag in ("linea_error", "tok_error"):
                self.editor.tag_remove(tag, "1.0", tk.END)
            self.gutter.tag_remove("error", "1.0", tk.END)
        self._texto_previo = texto
        self._numerar()
        self._resaltar()
        self._cursor_movido()
        self.lbl_modificado.config(text="●" if self._texto() != self.texto_guardado else "")

    def _cursor_movido(self):
        lin, col = self.editor.index(tk.INSERT).split(".")
        self.lbl_cursor.config(text=f"Ln {lin}, Col {int(col) + 1}")
        self.editor.tag_remove("linea_actual", "1.0", tk.END)
        self.editor.tag_add("linea_actual", f"{lin}.0", f"{lin}.0+1l")
        self.gutter.tag_remove("actual", "1.0", tk.END)
        self.gutter.tag_add("actual", f"{lin}.0", f"{lin}.end")
        self.editor.tag_remove("foco", "1.0", tk.END)
        v = self._vivo_en(self.editor.index(tk.INSERT)) or self._vivo_en(
            self.editor.index("insert-1c"))
        if v:
            texto = f"⚠ {v['mensaje']}" + (f"   💡 {v['sugerencia']}" if v["sugerencia"] else "")
            self.lbl_estado.config(text=texto, fg=tm.AMARILLO if v["tipo"] == "lex" else tm.ROJO)
        else:
            self.lbl_estado.config(text=self._estado_base, fg=tm.MUY_TENUE)

    def _numerar(self):
        n = int(self.editor.index("end-1c").split(".")[0])
        errores = self.gutter.tag_ranges("error")
        lineas_err = {int(str(errores[i]).split(".")[0]) for i in range(0, len(errores), 2)}
        self.gutter.config(state=tk.NORMAL, width=max(3, len(str(n))))
        self.gutter.delete("1.0", tk.END)
        self.gutter.insert("1.0", "\n".join(str(i) for i in range(1, n + 1)), "der")
        for l in lineas_err:
            if l <= n:
                self.gutter.tag_add("error", f"{l}.0", f"{l}.end")
        self.gutter.config(state=tk.DISABLED)
        self.gutter.yview_moveto(self.editor.yview()[0])

    def _resaltar(self):
        for tag in list(tm.SINTAXIS) + ["COMENTARIO"]:
            self.editor.tag_remove(tag, "1.0", tk.END)
        tokens, err_lex = lx.tokenizar(self._texto())
        self._revision_lexica(err_lex)
        for t in tokens:
            if t.tipo in tm.SINTAXIS:
                ini = f"{t.linea}.{t.columna - 1}"
                self.editor.tag_add(t.tipo, ini, f"{ini}+{t.largo}c")
        for i, linea in enumerate(self._texto().split("\n"), start=1):
            dentro = False
            for j, c in enumerate(linea):
                if c == '"':
                    dentro = not dentro
                elif c == "#" and not dentro:
                    self.editor.tag_add("COMENTARIO", f"{i}.{j}", f"{i}.end")
                    break

    # ------------------------------------------------- errores en vivo
    def _revision_lexica(self, err_lex):
        """Marca al instante (en amarillo) los errores lexicos mientras se escribe."""
        self.editor.tag_remove("vivo_lex", "1.0", tk.END)
        self.vivos = [v for v in self.vivos if v["tipo"] == "sin"]
        for e in err_lex:
            ini = f"{e.linea}.{e.columna - 1}"
            fin = f"{ini}+{e.largo}c"
            self.editor.tag_add("vivo_lex", ini, fin)
            self.vivos.append(dict(tipo="lex", ini=ini, fin=self.editor.index(fin), linea=e.linea,
                                   titulo=f"Error léxico {e.codigo} · {e.tipo.nombre}",
                                   mensaje=e.mensaje[0].upper() + e.mensaje[1:],
                                   sugerencia=e.sugerencia))
        self._err_lex_vivos = err_lex
        self._pintar_gutter_vivo()
        # la revision sintactica espera a que se deje de teclear un momento
        if self._job_sintaxis:
            self.root.after_cancel(self._job_sintaxis)
        self._job_sintaxis = self.root.after(450, self._revision_sintactica)

    def _revision_sintactica(self):
        """Marca en rojo los errores sintacticos (sin repetir lineas con error lexico)."""
        self._job_sintaxis = None
        self.editor.tag_remove("vivo_sin", "1.0", tk.END)
        self.vivos = [v for v in self.vivos if v["tipo"] == "lex"]
        tokens, _ = lx.tokenizar(self._texto())
        parser = Parser(tokens)
        try:
            parser.programa()
        except Exception:
            pass
        principales, _ = separar_cascada(self._err_lex_vivos, parser.errores)
        for e in principales:
            t = e.ubicacion
            if t.tipo == lx.EOF:
                if not self._texto().strip():
                    continue
                ini, fin = "end-2c", "end-1c"
            else:
                ini = f"{t.linea}.{t.columna - 1}"
                fin = f"{ini}+{max(1, t.largo)}c"
            ini, fin = self.editor.index(ini), self.editor.index(fin)
            self.editor.tag_add("vivo_sin", ini, fin)
            enc = "fin de archivo" if e.token.tipo == lx.EOF else f"'{e.token.lexema}'"
            nombre = f" {e.codigo} · {e.tipo.nombre}" if e.tipo else ""
            self.vivos.append(dict(tipo="sin", ini=ini, fin=fin, linea=int(ini.split(".")[0]),
                                   titulo=f"Error sintáctico{nombre}",
                                   mensaje=f"{e.mensaje[0].upper() + e.mensaje[1:]} (se encontró {enc})",
                                   sugerencia=e.sugerencia))
        self._pintar_gutter_vivo()
        self._cursor_movido()

    def _pintar_gutter_vivo(self):
        for tag in ("g_lex", "g_sin"):
            self.gutter.tag_remove(tag, "1.0", tk.END)
        for v in self.vivos:
            self.gutter.tag_add("g_lex" if v["tipo"] == "lex" else "g_sin",
                                f"{v['linea']}.0", f"{v['linea']}.end")
        n_lex = sum(1 for v in self.vivos if v["tipo"] == "lex")
        n_sin = len(self.vivos) - n_lex
        if not self.vivos:
            self.lbl_vivo.config(text="✓ sin errores", fg=tm.VERDE)
        else:
            partes = []
            if n_lex:
                partes.append(f"{n_lex} léxico" + ("" if n_lex == 1 else "s"))
            if n_sin:
                partes.append(f"{n_sin} sintáctico" + ("" if n_sin == 1 else "s"))
            self.lbl_vivo.config(text="⚠ " + " · ".join(partes),
                                 fg=tm.AMARILLO if n_lex else tm.ROJO)

    def _vivo_en(self, indice):
        for v in self.vivos:
            if self.editor.compare(v["ini"], "<=", indice) and self.editor.compare(indice, "<", v["fin"]):
                return v
        return None

    def _tip_mover(self, e):
        v = self._vivo_en(self.editor.index(f"@{e.x},{e.y}"))
        if v is None:
            self._tip_ocultar()
            return
        if self._tip is None:
            self._tip = tk.Toplevel(self.root)
            self._tip.wm_overrideredirect(True)
            self._tip.attributes("-topmost", True)
            marco = tk.Frame(self._tip, bg=tm.ELEVADO, highlightthickness=1,
                             highlightbackground=tm.BORDE)
            marco.pack()
            self._tip_titulo = tk.Label(marco, bg=tm.ELEVADO, font=(tm.UI, 9, "bold"),
                                        anchor=tk.W, justify=tk.LEFT)
            self._tip_titulo.pack(fill=tk.X, padx=px(10), pady=(px(7), 0))
            self._tip_msg = tk.Label(marco, bg=tm.ELEVADO, fg=tm.TEXTO, font=(tm.UI, 9),
                                     anchor=tk.W, justify=tk.LEFT, wraplength=px(420))
            self._tip_msg.pack(fill=tk.X, padx=px(10), pady=(px(2), 0))
            self._tip_sug = tk.Label(marco, bg=tm.ELEVADO, fg=tm.VERDE, font=(tm.UI, 9),
                                     anchor=tk.W, justify=tk.LEFT, wraplength=px(420))
            self._tip_sug.pack(fill=tk.X, padx=px(10), pady=(px(4), px(7)))
        self._tip_titulo.config(text=v["titulo"], fg=tm.AMARILLO if v["tipo"] == "lex" else tm.ROJO)
        self._tip_msg.config(text=v["mensaje"])
        self._tip_sug.config(text=f"💡 {v['sugerencia']}" if v["sugerencia"] else "")
        if v["sugerencia"]:
            self._tip_sug.pack(fill=tk.X, padx=px(10), pady=(px(4), px(7)))
        else:
            self._tip_sug.pack_forget()
        self._tip.geometry(f"+{e.x_root + px(14)}+{e.y_root + px(18)}")
        self._tip.deiconify()

    def _tip_ocultar(self):
        if self._tip is not None:
            self._tip.withdraw()

    def ir_a_linea(self, linea, col=1):
        if not linea:
            return
        pos = f"{linea}.{max(col - 1, 0)}"
        self.editor.mark_set(tk.INSERT, pos)
        self.editor.see(pos)
        self._cursor_movido()
        self.editor.tag_add("foco", f"{linea}.0", f"{linea}.0+1l")

    # ========================================================== archivos
    def _titulo(self):
        nombre = os.path.basename(self.ruta_actual) if self.ruta_actual else "sin título.bf"
        self.root.title(f"{nombre} — BugFile")
        self.lbl_archivo.config(text=nombre)

    def _poner_texto(self, contenido):
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", contenido)
        self.editor.edit_reset()
        self.texto_guardado = contenido
        self._limpiar_resultados()
        self._despues_de_editar()
        self.editor.mark_set(tk.INSERT, "1.0")
        self._cursor_movido()
        self._titulo()

    def cargar_archivo(self, ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                contenido = f.read()
        except OSError as e:
            messagebox.showerror("Error", f"No se pudo abrir:\n{e}")
            return
        self.ruta_actual = ruta
        self._poner_texto(contenido)
        self._estado(f"Abierto {ruta}")

    def abrir(self):
        ruta = filedialog.askopenfilename(initialdir=CARPETA, filetypes=[
            ("Programas BugFile", "*.bf"), ("Texto", "*.txt"), ("Todos", "*.*")])
        if ruta:
            self.cargar_archivo(ruta)

    def guardar(self):
        ruta = self.ruta_actual or filedialog.asksaveasfilename(
            initialdir=CARPETA, defaultextension=".bf", filetypes=[("Programas BugFile", "*.bf")])
        if not ruta:
            return
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(self._texto())
        self.ruta_actual = ruta
        self.texto_guardado = self._texto()
        self.lbl_modificado.config(text="")
        self._titulo()
        self._estado(f"Guardado {ruta}")

    def nuevo(self):
        self.ruta_actual = None
        self._poner_texto('CARPETA origen = "C:/Descargas";\n\nREGLA nueva {\n    \n}\n')
        self.texto_guardado = ""
        self._estado("Nuevo programa")

    # ========================================================== analisis
    def _pildora(self, estado, n=0):
        if estado == "pendiente":
            self.pildora.config(text="○  sin analizar", fg=tm.TENUE)
        elif estado == "ok":
            self.pildora.config(text="●  programa válido", fg=tm.VERDE)
        else:
            self.pildora.config(text=f"●  {n} error" + ("" if n == 1 else "es"), fg=tm.ROJO)

    def _limpiar_resultados(self):
        for t in (self.tabla_err, self.tabla_tok, self.tabla_sim, self.arbol):
            t.delete(*t.get_children())
        self.diagrama.limpiar()
        self.modelo = None
        for tag in ("linea_error", "tok_error", "foco"):
            self.editor.tag_remove(tag, "1.0", tk.END)
        self.gutter.tag_remove("error", "1.0", tk.END)
        for c in self.pestanas:
            self._insignia(c, "")
        self._pildora("pendiente")
        self.vacio_err.config(text="Pulsa  Analizar  (F5) para revisar el programa", fg=tm.MUY_TENUE)
        self.vacio_err.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        for clave in self.paneles_err:
            self._limpiar_panel_errores(clave)
        self.vacio_tok.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        self.vacio_sim.config(text="La tabla de símbolos aparecerá aquí después de analizar")
        self.vacio_sim.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        self.vacio_arbol.config(text=TEXTO_VACIO_AST, fg=tm.MUY_TENUE)
        self.vacio_arbol.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

    def analizar(self):
        self._limpiar_resultados()
        self._resaltar()

        tokens, err_lex = lx.tokenizar(self._texto())
        parser = Parser(tokens)
        ast = parser.programa()
        err_sin, derivados = separar_cascada(err_lex, parser.errores)

        # tokens
        self.vacio_tok.place_forget()
        for i, t in enumerate(tokens, start=1):
            tags = (t.tipo, "par") if i % 2 == 0 else (t.tipo,)
            tipo = f"{t.tipo}  (recuperado)" if t.recuperado else t.tipo
            self.tabla_tok.insert("", tk.END, values=(i, tipo, t.lexema, t.linea, t.columna),
                                  tags=tags)
        self._insignia("tokens", str(len(tokens)))

        # listas de errores con recomendaciones
        self._llenar_panel_errores("lexicos", [
            (e.codigo, e.linea, e.columna, e.mensaje, e.lexema, e.sugerencia) for e in err_lex])
        filas_sin = []
        for e in err_sin:
            u = e.ubicacion
            enc = "fin de archivo" if e.token.tipo == lx.EOF else e.token.lexema
            filas_sin.append((e.codigo, u.linea, u.columna, e.mensaje, enc, e.sugerencia))
        self._llenar_panel_errores("sintacticos", filas_sin)

        # todos los problemas juntos (tag, tipo, linea, col, mensaje, encontrado, largo)
        filas = [("lex", f"Léxico {e.codigo}", e.linea, e.columna,
                  f"{e.mensaje}  →  {e.sugerencia}", e.lexema, e.largo) for e in err_lex]
        for e in err_sin:
            u = e.ubicacion
            largo = max(1, u.largo) if u.tipo != lx.EOF else 1
            filas.append(("sin", f"Sintáctico {e.codigo}", u.linea, u.columna,
                          f"{e.mensaje}  →  {e.sugerencia}",
                          "fin de archivo" if e.token.tipo == lx.EOF else e.token.lexema, largo))
        filas.sort(key=lambda f: (f[2], f[3]))
        for tag, tipo, lin, col, msg, enc, largo in filas:
            self.tabla_err.insert("", tk.END, values=("●", f"Ln {lin}, Col {col}", tipo,
                                                      msg[0].upper() + msg[1:], enc), tags=(tag,))
            self._marcar_error(lin, col, largo)

        # tabla de simbolos
        simbolos = parser.tabla_simbolos.todos()
        for i, sim in enumerate(simbolos, start=1):
            tags = (sim.tipo.name, "par") if i % 2 == 0 else (sim.tipo.name,)
            self.tabla_sim.insert("", tk.END, values=(sim.nombre, sim.tipo.value, sim.linea,
                                                      sim.usos, sim.valor), tags=tags)
        if simbolos:
            self.vacio_sim.place_forget()
            self._insignia("simbolos", str(len(simbolos)))
        else:
            self.vacio_sim.config(text="Sin símbolos (el programa no declara nombres)")

        total = len(filas)

        # AST: solo se construye si el programa no tiene ningun error
        if total == 0:
            self.modelo = construir_modelo(ast)
            self.vacio_arbol.place_forget()
            self._refrescar_arbol()
        else:
            self.modelo = None
            self.arbol.delete(*self.arbol.get_children())
            self.diagrama.limpiar()
            self.vacio_arbol.config(text=TEXTO_AST_CON_ERRORES, fg=tm.ROJO)
            self.vacio_arbol.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
            self.vacio_arbol.lift()

        if total == 0:
            self.vacio_err.config(text="✓  Sin problemas: el programa es válido", fg=tm.VERDE)
            self._pildora("ok")
            self.seleccionar_pestana("arbol")
            self._estado(f"Análisis correcto · {len(tokens)} tokens · "
                         f"{sum(1 for h in ast.hijos if h.tipo == 'regla')} reglas")
        else:
            self.vacio_err.place_forget()
            self._insignia("problemas", str(total), tm.ROJO)
            self._pildora("error", total)
            self.seleccionar_pestana("problemas")
            extra = (f" · {len(derivados)} derivado(s) de errores léxicos omitido(s)"
                     if derivados else "")
            self._estado(f"{len(err_lex)} error(es) léxico(s) · {len(err_sin)} error(es) "
                         f"sintáctico(s){extra} · selecciona un problema para ir a la línea")

    def _marcar_error(self, linea, col, largo):
        self.editor.tag_add("linea_error", f"{linea}.0", f"{linea}.0+1l")
        ini = f"{linea}.{col - 1}"
        self.editor.tag_add("tok_error", ini, f"{ini}+{largo}c")
        self.gutter.tag_add("error", f"{linea}.0", f"{linea}.end")

    # ------------------------------------------------------------ arbol
    def cambiar_vista_arbol(self, vista):
        self.vista_arbol = vista
        for c, l in self.seg.items():
            l.config(bg=tm.BORDE if c == vista else tm.ELEVADO,
                     fg=tm.TEXTO if c == vista else tm.TENUE)
        if vista == "lista":
            self.diagrama.pack_forget()
            self.herr_diag.pack_forget()
            self.marco_lista.pack(fill=tk.BOTH, expand=True, padx=px(6), pady=(px(4), px(6)))
            self.herr_lista.pack(side=tk.LEFT)
        else:
            self.marco_lista.pack_forget()
            self.herr_lista.pack_forget()
            self.diagrama.pack(fill=tk.BOTH, expand=True)
            self.herr_diag.pack(side=tk.LEFT)
        self._refrescar_arbol()
        self.vacio_arbol.lift()

    def _refrescar_arbol(self):
        if not self.modelo:
            return
        ver_expr = self.ver_expresiones.get()
        if self.vista_arbol == "lista":
            self.arbol.delete(*self.arbol.get_children())
            self._insertar_lista("", self.modelo, ver_expr)
        else:
            self.diagrama.mostrar(self.modelo, ver_expr)

    def _insertar_lista(self, padre, n, ver_expr):
        tags = (n.tipo, "expr") if n.es_expresion else (n.tipo,)
        abierto = n.abierto or (ver_expr and not n.es_expresion)
        item = self.arbol.insert(padre, tk.END, text=f"  {n.titulo}", open=abierto, tags=tags,
                                 values=(n.detalle, n.linea or ""))
        for h in n.hijos:
            if h.es_expresion and not ver_expr:
                continue
            self._insertar_lista(item, h, ver_expr)

    def _expandir(self, abrir):
        def rec(item):
            self.arbol.item(item, open=abrir)
            for h in self.arbol.get_children(item):
                rec(h)
        for r in self.arbol.get_children():
            rec(r)
        if not abrir:
            for r in self.arbol.get_children():
                self.arbol.item(r, open=True)

    def _nodo_lista(self, _=None):
        sel = self.arbol.selection()
        if sel:
            linea = self.arbol.item(sel[0], "values")[1]
            if str(linea).isdigit():
                self.ir_a_linea(int(linea))

    # ------------------------------------------------- tablas -> editor
    def _ir_a_error(self, _=None):
        sel = self.tabla_err.selection()
        if not sel:
            return
        m = re.match(r"Ln (\d+), Col (\d+)", self.tabla_err.item(sel[0], "values")[1])
        if m:
            self.ir_a_linea(int(m.group(1)), int(m.group(2)))

    def _ir_a_fila(self, tabla):
        sel = tabla.selection()
        if not sel:
            return
        m = re.match(r"Ln (\d+), Col (\d+)", tabla.item(sel[0], "values")[2])
        if m:
            self.ir_a_linea(int(m.group(1)), int(m.group(2)))

    def _marcar_token(self, _=None):
        sel = self.tabla_tok.selection()
        self.editor.tag_remove("foco", "1.0", tk.END)
        if not sel:
            return
        _, tipo, lexema, linea, col = self.tabla_tok.item(sel[0], "values")
        tipo = str(tipo).split()[0]
        if tipo == lx.EOF:
            return
        ini = f"{linea}.{int(col) - 1}"
        largo = len(str(lexema)) + (2 if tipo == lx.TEXTO else 0)
        self.editor.see(ini)
        self.editor.tag_add("foco", ini, f"{ini}+{largo}c")

    def _estado(self, msg):
        self._estado_base = msg
        self.lbl_estado.config(text=msg, fg=tm.MUY_TENUE)


# ======================================================================
def _ajustes_windows(root):
    """Barra de titulo oscura en Windows 10/11."""
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        valor = ctypes.c_int(1)
        for atributo in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, atributo, ctypes.byref(valor), ctypes.sizeof(valor)) == 0:
                break
    except Exception:
        pass


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # texto nitido con escala de pantalla
    except Exception:
        pass
    root = tk.Tk()
    tm.aplicar_tema(root)
    _ajustes_windows(root)
    BugFileIDE(root)
    _traer_al_frente(root)
    _log(f"ventana creada en {root.winfo_x()},{root.winfo_y()} "
         f"tamano {root.winfo_width()}x{root.winfo_height()} "
         f"pantalla {root.winfo_screenwidth()}x{root.winfo_screenheight()}")
    root.mainloop()
    _log("ventana cerrada por el usuario")


def _traer_al_frente(root):
    """Windows a veces abre la ventana detras del Explorador: la forzamos al frente."""
    root.update_idletasks()
    root.deiconify()
    root.lift()
    root.attributes("-topmost", True)
    root.after(600, lambda: root.attributes("-topmost", False))
    root.focus_force()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Sin consola (pythonw) un error pasaria desapercibido: se guarda y se muestra.
        import traceback
        detalle = traceback.format_exc()
        _log("ERROR:\n" + detalle)
        with open(os.path.join(CARPETA, "bugfile_error.log"), "w", encoding="utf-8") as f:
            f.write(detalle)
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("BugFile - error al iniciar",
                                 detalle[-1500:] + "\n\nDetalle guardado en bugfile_error.log")
        except Exception:
            pass
        raise
