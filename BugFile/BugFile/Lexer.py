"""
Analizador lexico de BugFile.

Implementa el AFD descrito en el documento (q0 ... q18) con la regla de
coincidencia mas larga. Produce una lista de objetos Token que consume
el analizador sintactico (parser_bugfile.py).

Los errores que puede reportar estan definidos en Errores.py (CATALOGO_LEXICO).
Ante un error, el lexer intenta recuperarse emitiendo el token que se
quiso escribir (Token.recuperado = True) para evitar errores en cascada.
"""
import difflib
import re

from TiposTokens import *          # noqa: F401,F403  (tipos de token y tablas reservadas)
from Token import Token
from Errores import ErrorLexico
import Errores as el
# caracteres que cortan una "corrida" de texto pegado (sin espacios)
_CORTE = set(' \t\r\n"=<>!+{};#')
# donde termina hacia atras un texto al que le falta la comilla de apertura
_CORTE_ATRAS = set('"={};+<>!\n')


class Lexer:
    """AFD de BugFile con recuperacion de errores.

    Cuando encuentra un error lexico lo reporta y, si puede deducir lo que
    se quiso escribir, emite igualmente el token corregido (recuperado=True).
    Asi el parser no genera errores en cascada por un fallo que ya se reporto.
    """

    def __init__(self, fuente: str):
        self.src = fuente
        self.pos = 0
        self.linea = 1
        self.col = 1
        self.tokens: list[Token] = []
        self.errores: list[ErrorLexico] = []

    # -- utilidades -------------------------------------------------------
    def _ver(self, k=0):
        i = self.pos + k
        return self.src[i] if i < len(self.src) else ""

    def _avanzar(self):
        c = self.src[self.pos]
        self.pos += 1
        if c == "\n":
            self.linea += 1
            self.col = 1
        else:
            self.col += 1
        return c

    def _avanzar_hasta(self, fin):
        while self.pos < fin:
            self._avanzar()

    def _emitir(self, tipo, lexema, linea, col, ancho=0, recuperado=False):
        self.tokens.append(Token(tipo, lexema, linea, col, ancho, recuperado))

    def _error(self, tipo: "el.TipoErrorLexico", linea, col, lexema="", ancho=0, nota=""):
        msg = tipo.mensaje.format(lexema=lexema)
        self.errores.append(ErrorLexico(msg, linea, col, lexema, tipo.codigo, ancho, nota))

    def _ultimo(self):
        return self.tokens[-1] if self.tokens else None

    def _linea_actual(self, pos):
        ini = self.src.rfind("\n", 0, pos) + 1
        fin = self.src.find("\n", pos)
        return ini, (len(self.src) if fin == -1 else fin)

    def _linea_corregida(self, pos, insertar="", quitar=0):
        """Devuelve la linea de `pos` con `insertar` puesto en `pos` (o `quitar` caracteres),
        sin el comentario final, para mostrarla como ejemplo de correccion."""
        ini, fin = self._linea_actual(pos)
        linea = self.src[ini:pos] + insertar + self.src[pos + quitar:fin]
        dentro = False
        for i, ch in enumerate(linea):
            if ch == '"':
                dentro = not dentro
            elif ch == "#" and not dentro:
                linea = linea[:i]
                break
        return linea.strip()

    @staticmethod
    def _clasificar(lex):
        """Tipo de token de una palabra bien formada, o None si no es valida."""
        if not lex or not lex.isascii():
            return None
        if lex.isupper() and lex[0] != "_" and all(ch.isalpha() or ch == "_" for ch in lex):
            if lex in PALABRAS_RESERVADAS:
                return PALABRA_RESERVADA
            if lex in OPERADORES_LOGICOS:
                return OP_LOGICO
            if lex in UNIDADES:
                return UNIDAD
            return None
        if lex[0].islower() and all(ch.islower() or _es_digito(ch) or ch == "_" for ch in lex):
            return ATRIBUTO if lex in ATRIBUTOS else ID
        return None

    # -- AFD principal (estado q0) -----------------------------------------
    def tokenizar(self):
        while self.pos < len(self.src):
            c = self._ver()
            lin, col = self.linea, self.col

            if c in " \t\r\n":                       # ESPACIO -> ignorar
                self._avanzar()
            elif c == "#":                            # COMENTARIO -> ignorar
                while self._ver() not in ("\n", ""):
                    self._avanzar()
            elif (c.isalpha() or c == "_" or _es_digito(c)) and self._texto_sin_comillas(lin, col):
                pass                                  # ruta o archivo sin comillas
            elif c.isalpha() or c == "_":             # q1/q2: palabras
                self._palabra(lin, col)
            elif _es_digito(c):                       # q3..q5: numeros
                self._numero(lin, col)
            elif c == '"':                            # q6..q7: textos
                self._texto(lin, col)
            else:                                     # q8..q18: simbolos
                self._simbolo(lin, col)

        self._emitir(EOF, "$", self.linea, self.col)
        return self.tokens, self.errores

    # -- texto pegado sin comillas: C:/Descargas, Viejos.zip ---------------
    def _texto_sin_comillas(self, lin, col):
        fin = self.pos
        while fin < len(self.src) and self.src[fin] not in _CORTE:
            fin += 1
        corrida = self.src[self.pos:fin]
        if not any(ch.isalpha() for ch in corrida):
            return False
        if re.fullmatch(r"\d[\d.]*[A-Za-z]*", corrida):       # 1.5GB, 10mb -> numeros
            return False
        if not (re.search(r"[/\\:]", corrida) or re.search(r"\w\.[A-Za-z]", corrida)):
            return False
        nota = ("Los textos (rutas, nombres de archivo) van entre comillas dobles. Escribe: "
                + self._linea_corregida(self.pos, f'"{corrida}"', len(corrida)))
        self._avanzar_hasta(fin)
        self._error(el.TEXTO_SIN_COMILLAS, lin, col, corrida, nota=nota)
        self._emitir(TEXTO, corrida, lin, col, ancho=len(corrida), recuperado=True)
        return True

    # -- palabras -------------------------------------------------------------
    def _leer_palabra(self):
        """Consume letras (de cualquier alfabeto), digitos y '_' y devuelve el lexema."""
        ini = self.pos
        while (c := self._ver()) and (c.isalpha() or _es_digito(c) or c == "_"):
            self._avanzar()
        return self.src[ini:self.pos]

    def _recuperar(self, lex_corregido, lin, col, ancho):
        tipo = self._clasificar(lex_corregido)
        if tipo:
            self._emitir(tipo, lex_corregido, lin, col, ancho=ancho, recuperado=True)

    def _palabra(self, lin, col):
        lex = self._leer_palabra()
        letras = [ch for ch in lex if ch.isalpha()]
        tipo = self._clasificar(lex)
        if tipo:
            self._emitir(tipo, lex, lin, col)
            return

        previo = self._ultimo()
        espera_texto = previo is not None and (
            (previo.tipo == PALABRA_RESERVADA
             and previo.lexema in ACCIONES_CON_ARG | {"EXCLUIR_CARPETA"})
            or previo.lexema in ("+", "=="))

        if any(not ch.isascii() for ch in letras):              # acentos, ñ, ...
            corregido = el.sin_acentos(lex)
            self._error(el.LETRA_NO_PERMITIDA, lin, col, lex)
            self._recuperar(corregido, lin, col, len(lex))
        elif lex[0] == "_":
            self._error(el.INICIO_GUION_BAJO, lin, col, lex)
            self._recuperar(lex.lstrip("_"), lin, col, len(lex))
        elif lex[0].isupper() and not any(ch.islower() for ch in letras):
            parecida = difflib.get_close_matches(lex, el.vocabulario_mayus(), n=1, cutoff=0.8)
            nota = ""
            if espera_texto and not parecida:
                nota = (f'Si es un nombre de carpeta o archivo, va entre comillas: '
                        + self._linea_corregida(self.pos - len(lex), f'"{lex}"', len(lex)))
            self._error(el.PALABRA_DESCONOCIDA, lin, col, lex, nota=nota)
            if parecida:
                self._recuperar(parecida[0], lin, col, len(lex))
            elif espera_texto:                         # MOVER DOCUMENTOS; -> "DOCUMENTOS"
                self._emitir(TEXTO, lex, lin, col, ancho=len(lex), recuperado=True)
        else:                                                    # Mover, miArchivo
            nota = ""
            if espera_texto and lex.upper() not in el.vocabulario_mayus():
                nota = ("Si es un nombre de carpeta o archivo, ponlo entre comillas: "
                        + self._linea_corregida(self.pos - len(lex), f'"{lex}"', len(lex))
                        + f"  ·  si es un identificador, en minúsculas: {el.a_minusculas(lex)}")
            self._error(el.MAYUSCULAS_MEZCLADAS, lin, col, lex, nota=nota)
            if lex.upper() in el.vocabulario_mayus():
                self._recuperar(lex.upper(), lin, col, len(lex))
            else:
                self._recuperar(el.a_minusculas(lex), lin, col, len(lex))

    # -- numeros --------------------------------------------------------------
    def _digitos(self):
        while _es_digito(self._ver()):
            self._avanzar()

    def _numero(self, lin, col):
        ini = self.pos
        self._digitos()                                        # q3
        tipo, error = ENTERO, None
        if self._ver() == ".":
            self._avanzar()
            if _es_digito(self._ver()):                        # q4 -> q5
                self._digitos()
                tipo = REAL
                while self._ver() == "." and _es_digito(self._ver(1)):
                    self._avanzar()
                    self._digitos()
                    error = el.NUMERO_VARIOS_PUNTOS
            else:                                              # "1." sin decimales
                error = el.REAL_INCOMPLETO
        fin_num = self.pos
        c = self._ver()
        if c and (c.islower() or c == "_" or (c.isalpha() and not c.isascii())):
            self._leer_palabra()                               # "10mb", "5abc"
            error = error or el.NUMERO_CON_LETRAS
        lex = self.src[ini:self.pos]
        if not error:
            self._emitir(tipo, lex, lin, col)
            return

        self._error(error, lin, col, lex)
        # recuperacion: se entrega al parser el numero (y la unidad) que se quiso escribir
        num = self.src[ini:fin_num]
        if error is el.NUMERO_VARIOS_PUNTOS:
            num = ".".join(num.split(".")[:2])
        elif error is el.REAL_INCOMPLETO:
            num = num.rstrip(".")
        self._emitir(REAL if "." in num else ENTERO, num, lin, col,
                     ancho=fin_num - ini, recuperado=True)
        letras = self.src[fin_num:self.pos]
        if letras.upper() in UNIDADES:
            self._emitir(UNIDAD, letras.upper(), lin, col + (fin_num - ini),
                         ancho=len(letras), recuperado=True)

    # -- textos ---------------------------------------------------------------
    def _texto(self, lin, col):
        q = self.pos                                  # posicion de la comilla
        ini_l, fin_l = self._linea_actual(q)
        cierre = self.src.find('"', q + 1, fin_l)
        if cierre != -1:                              # q7: aceptacion
            self._avanzar_hasta(cierre + 1)
            self._emitir(TEXTO, self.src[q + 1:cierre], lin, col)
            return

        # --- comilla sin pareja en la linea: ¿falta la de apertura o la de cierre?
        sig = self.src[q + 1] if q + 1 < fin_l else ""
        inicio = self._inicio_texto_sin_apertura(q, ini_l)
        if inicio is not None and (sig == "" or sig in ' \t\r;{}+#'):
            self._falta_apertura(inicio, q, lin)
            return
        anterior = self.src[ini_l:q].rstrip()
        resto = self.src[q + 1:fin_l].split("#")[0]          # sin el comentario final
        if anterior.endswith('"') and not any(ch.isalnum() for ch in resto):
            self._avanzar()                           # comilla de mas tras un texto cerrado
            self._error(el.COMILLA_SOBRANTE, lin, col, '"', ancho=1,
                        nota="Sobra esta comilla; elimínala: "
                             + self._linea_corregida(q, "", 1))
            return
        self._falta_cierre(q, fin_l, lin, col)

    def _inicio_texto_sin_apertura(self, q, ini_l):
        """Si justo antes de la comilla hay palabras pegadas (p. ej. `MOVER Documentos";`),
        devuelve la posicion donde deberia ir la comilla de apertura."""
        if q == ini_l or self.src[q - 1] in " \t":
            return None
        k = q
        while k > ini_l and self.src[k - 1] not in _CORTE_ATRAS:
            k -= 1
        inicio = None
        for m in reversed(list(re.finditer(r"\S+", self.src[k:q]))):
            if m.group() in PALABRAS_RESERVADAS | OPERADORES_LOGICOS:
                break
            inicio = k + m.start()
        return inicio

    def _falta_apertura(self, inicio, q, lin):
        """`MOVER Documentos";` -> se reporta en `Documentos` y se recupera como texto."""
        ini_l, _ = self._linea_actual(q)
        col_ini = inicio - ini_l + 1
        contenido = self.src[inicio:q]
        # se descartan los tokens y errores que el lexer ya genero para esas palabras
        self.tokens = [t for t in self.tokens if not (t.linea == lin and t.columna >= col_ini)]
        self.errores = [e for e in self.errores if not (e.linea == lin and e.columna >= col_ini)]
        self._avanzar()                                # consume la comilla
        nota = ("Falta la comilla de apertura. Escribe: "
                + self._linea_corregida(inicio, '"'))
        self._error(el.FALTA_COMILLA_APERTURA, lin, col_ini, contenido + '"',
                    ancho=q - inicio + 1, nota=nota)
        self._emitir(TEXTO, contenido, lin, col_ini, ancho=q - inicio + 1, recuperado=True)

    def _falta_cierre(self, q, fin_l, lin, col):
        """`MOVER "Documentos;` -> la comilla de cierre va antes del ';' (o '{', '}', '#')."""
        resto = self.src[q + 1:fin_l]
        corte = len(resto)
        for simbolo in (";", "{", "}", "#"):
            i = resto.find(simbolo)
            if i != -1:
                corte = min(corte, i)
        contenido = resto[:corte].rstrip()
        fin = q + 1 + len(contenido)
        self._avanzar_hasta(fin)
        if contenido:
            nota = "Falta la comilla de cierre. Escribe: " + self._linea_corregida(fin, '"')
        else:
            nota = ("Comilla sin texto: escribe el texto entre dos comillas o elimínala: "
                    + self._linea_corregida(q, '"Destino"', 1))
        self._error(el.TEXTO_SIN_CERRAR, lin, col, self.src[q:fin], ancho=max(1, fin - q),
                    nota=nota)
        if contenido:
            self._emitir(TEXTO, contenido, lin, col, ancho=fin - q, recuperado=True)

    # -- simbolos -------------------------------------------------------------
    def _simbolo(self, lin, col):
        c, sig = self._ver(), self._ver(1)
        dos = c + sig
        if dos in ("==", "!=", "<=", ">="):
            self._avanzar(); self._avanzar()
            self._emitir(OP_RELACIONAL, dos, lin, col)
        elif c in "<>":
            self._avanzar()
            self._emitir(OP_RELACIONAL, c, lin, col)
        elif c == "!":
            self._avanzar()
            self._error(el.OPERADOR_INCOMPLETO, lin, col, c)
            self._emitir(OP_RELACIONAL, "!=", lin, col, ancho=1, recuperado=True)
        elif c == "=":
            self._avanzar()
            self._emitir(ASIGNACION, c, lin, col)
        elif c == "+":
            self._avanzar()
            self._emitir(OP_ARITMETICO, c, lin, col)
        elif c in "{};":
            self._avanzar()
            self._emitir(DELIMITADOR, c, lin, col)
        else:
            self._avanzar()                           # descartar y seguir
            self._error(el.CARACTER_INVALIDO, lin, col, c)


def _es_digito(c):
    return "0" <= c <= "9" if c else False


def tokenizar(fuente: str):
    return Lexer(fuente).tokenizar()
