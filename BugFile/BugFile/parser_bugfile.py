"""
Analizador sintactico de BugFile (descendente recursivo, LL(1)).

Gramatica (EBNF):

    programa      ::= decl_carpeta { regla } EOF
    decl_carpeta  ::= "CARPETA" ID "=" TEXTO ";"
    regla         ::= "REGLA" ID bloque
    bloque        ::= "{" { sentencia } "}"
    sentencia     ::= condicional | accion
    condicional   ::= "SI" expresion bloque [ parte_sino ]
    parte_sino    ::= "SINO" ( "SI" expresion bloque [ parte_sino ] | bloque )
    expresion     ::= termino_y { "O" termino_y }
    termino_y     ::= comparacion { "Y" comparacion }
    comparacion   ::= ATRIBUTO OP_RELACIONAL valor
    valor         ::= TEXTO | numero [ UNIDAD ]
    numero        ::= ENTERO | REAL
    accion        ::= ( "MOVER" | "COPIAR" | "RENOMBRAR" | "COMPRIMIR" ) concat ";"
                    | "BORRAR" ";"
    concat        ::= operando { "+" operando }
    operando      ::= TEXTO | ATRIBUTO | ID

Uso:
    python parser_bugfile.py                 # analiza prueba.bf
    python parser_bugfile.py archivo.bf      # analiza otro archivo
    python parser_bugfile.py archivo.bf -t   # muestra tambien los tokens

Los errores que puede reportar estan definidos en errores_sintacticos.py.
"""
import sys
from dataclasses import dataclass, field

from lexer_bugfile import (
    tokenizar, Token,
    PALABRA_RESERVADA, OP_LOGICO, UNIDAD, ATRIBUTO, ID, ENTERO, REAL, TEXTO,
    OP_RELACIONAL, OP_ARITMETICO, ASIGNACION, DELIMITADOR, EOF,
)
import errores_sintacticos as es

# ---------------------------------------------------------------------------
# Nodos del arbol sintactico (AST)
# ---------------------------------------------------------------------------
@dataclass
class Nodo:
    etiqueta: str                                  # texto para imprimir en consola
    hijos: list = field(default_factory=list)
    tipo: str = ""        # programa, carpeta, regla, bloque, si, sino, sinosi, condicion,
                          # logico, relacional, atributo, texto, numero, id, accion, concat, error
    valor: str = ""       # dato principal del nodo (nombre, operador, literal...)
    linea: int = 0        # linea del codigo fuente donde empieza

    def imprimir(self, prefijo="", ultimo=True, raiz=True):
        conector = "" if raiz else ("└── " if ultimo else "├── ")
        print(prefijo + conector + self.etiqueta)
        nuevo = prefijo if raiz else prefijo + ("    " if ultimo else "│   ")
        for i, h in enumerate(self.hijos):
            h.imprimir(nuevo, i == len(self.hijos) - 1, raiz=False)


class ErrorSintactico(Exception):
    def __init__(self, mensaje, token: Token, codigo="", previo: Token = None, dato=None,
                 siguientes=()):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.token = token        # token donde se detecto el error
        self.codigo = codigo      # codigo del catalogo (errores_sintacticos.py)
        self.previo = previo      # ultimo token valido antes del error
        self.dato = dato          # informacion extra (p. ej. linea de la '{' sin cerrar)
        self.siguientes = list(siguientes)   # tokens que vienen despues (contexto)

    @property
    def tipo(self):
        return es.POR_CODIGO.get(self.codigo)

    @property
    def sugerencia(self):
        return es.sugerir(self)

    @property
    def ubicacion(self) -> Token:
        """Token que conviene senalar: si falta ';' o '{' al final de una linea,
        se marca el ultimo token de esa linea y no el de la linea siguiente."""
        if self.previo is None:
            return self.token
        if (self.codigo in SENALAR_PREVIO
                and (self.token.tipo == EOF or self.token.linea > self.previo.linea)):
            return self.previo
        if self.codigo == "ES09" and self.token.tipo == EOF:
            return self.previo
        return self.token

    def __str__(self):
        return (f"[Error sintactico {self.codigo}] linea {self.token.linea}, col {self.token.columna}: "
                f"{self.mensaje} (se encontro '{self.token.lexema}')")


# Errores que se detectan "al llegar a la linea siguiente": si el token encontrado
# ya esta en otra linea, se senala el final de la linea donde realmente falta algo.
SENALAR_PREVIO = {"ES02", "ES03", "ES04", "ES05", "ES07", "ES08", "ES14", "ES15", "ES16"}


def separar_cascada(err_lex, err_sin):
    """Separa los errores sintacticos que casi seguro son consecuencia de un error
    lexico en la misma linea (se corrigen solos al arreglar el lexico).
    Devuelve (principales, derivados)."""
    lineas = {e.linea for e in err_lex}
    principales = [e for e in err_sin if e.ubicacion.linea not in lineas]
    derivados = [e for e in err_sin if e.ubicacion.linea in lineas]
    return principales, derivados


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
ACCIONES_CON_ARG = {"MOVER", "COPIAR", "RENOMBRAR", "COMPRIMIR"}


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0
        self.errores: list[ErrorSintactico] = []

    # -- utilidades -------------------------------------------------------
    @property
    def actual(self) -> Token:
        return self.tokens[self.i]

    def es(self, tipo, lexema=None) -> bool:
        t = self.actual
        return t.tipo == tipo and (lexema is None or t.lexema == lexema)

    def es_palabra(self, *lexemas) -> bool:
        return self.actual.tipo == PALABRA_RESERVADA and self.actual.lexema in lexemas

    @property
    def previo(self):
        return self.tokens[self.i - 1] if self.i > 0 else None

    def error(self, mensaje, codigo, dato=None) -> ErrorSintactico:
        return ErrorSintactico(mensaje, self.actual, codigo, self.previo, dato,
                               self.tokens[self.i + 1:self.i + 3])

    def consumir(self, tipo, lexema=None, esperado=None, codigo="") -> Token:
        if self.es(tipo, lexema):
            t = self.actual
            if t.tipo != EOF:
                self.i += 1
            return t
        raise self.error(f"se esperaba {esperado or lexema or tipo}", codigo)

    def delim(self, simbolo, codigo="") -> Token:
        return self.consumir(DELIMITADOR, simbolo, f"'{simbolo}'", codigo)

    def palabra(self, lexema, codigo="") -> Token:
        return self.consumir(PALABRA_RESERVADA, lexema, f"'{lexema}'", codigo)

    # -- recuperacion de errores (modo panico) ----------------------------
    def sincronizar(self, hasta_regla=False):
        """Descarta tokens hasta un punto seguro para seguir analizando."""
        while not self.es(EOF):
            if self.es_palabra("REGLA"):
                return
            if not hasta_regla:
                if self.es(DELIMITADOR, ";"):
                    self.i += 1
                    return
                if self.es(DELIMITADOR, "}") or self.es_palabra(
                        "SI", *ACCIONES_CON_ARG, "BORRAR"):
                    return
            self.i += 1

    # -- programa ::= decl_carpeta { regla } EOF ---------------------------
    def programa(self) -> Nodo:
        raiz = Nodo("Programa", tipo="programa", linea=1)
        try:
            raiz.hijos.append(self.decl_carpeta())
        except ErrorSintactico as e:
            self.errores.append(e)
            self.sincronizar(hasta_regla=True)

        while not self.es(EOF):
            if self.es_palabra("REGLA"):
                try:
                    raiz.hijos.append(self.regla())
                except ErrorSintactico as e:
                    self.errores.append(e)
                    self.i += 1 if self.es_palabra("REGLA") else 0
                    self.sincronizar(hasta_regla=True)
            else:
                self.errores.append(self.error(
                    "se esperaba 'REGLA' al nivel superior", es.SE_ESPERABA_REGLA.codigo))
                self.i += 1
                self.sincronizar(hasta_regla=True)
        return raiz

    # -- decl_carpeta ::= CARPETA ID "=" TEXTO ";" -------------------------
    def decl_carpeta(self) -> Nodo:
        t = self.palabra("CARPETA", es.FALTA_CARPETA.codigo)
        nombre = self.consumir(ID, esperado="un identificador (ej. origen)",
                               codigo=es.FALTA_NOMBRE_CARPETA.codigo)
        self.consumir(ASIGNACION, esperado="'='", codigo=es.FALTA_ASIGNACION.codigo)
        ruta = self.consumir(TEXTO, esperado="una ruta entre comillas", codigo=es.FALTA_RUTA.codigo)
        self.delim(";", es.FALTA_PUNTO_COMA.codigo)
        return Nodo(f'Carpeta {nombre.lexema} = "{ruta.lexema}"', tipo="carpeta",
                    valor=f'{nombre.lexema} = "{ruta.lexema}"', linea=t.linea)

    # -- regla ::= REGLA ID bloque -----------------------------------------
    def regla(self) -> Nodo:
        t = self.palabra("REGLA", es.SE_ESPERABA_REGLA.codigo)
        nombre = self.consumir(ID, esperado="el nombre de la regla",
                               codigo=es.FALTA_NOMBRE_REGLA.codigo)
        return Nodo(f"Regla {nombre.lexema}", [self.bloque("Cuerpo")], tipo="regla",
                    valor=nombre.lexema, linea=t.linea)

    # -- bloque ::= "{" { sentencia } "}" ----------------------------------
    def bloque(self, etiqueta="Bloque") -> Nodo:
        t = self.delim("{", es.FALTA_LLAVE_ABRE.codigo)
        nodo = Nodo(etiqueta, tipo="bloque", linea=t.linea)
        while not self.es(DELIMITADOR, "}"):
            if self.es(EOF) or self.es_palabra("REGLA"):
                raise self.error("falta '}' para cerrar el bloque", es.FALTA_LLAVE_CIERRA.codigo,
                                 dato=t.linea)
            try:
                nodo.hijos.append(self.sentencia())
            except ErrorSintactico as e:
                self.errores.append(e)
                avance = self.i
                self.sincronizar()
                if self.i == avance and not self.es(DELIMITADOR, "}"):
                    self.i += 1          # garantiza progreso
        self.delim("}", es.FALTA_LLAVE_CIERRA.codigo)
        return nodo

    # -- sentencia ::= condicional | accion --------------------------------
    def sentencia(self) -> Nodo:
        if self.es_palabra("SI"):
            return self.condicional()
        if self.es_palabra(*ACCIONES_CON_ARG, "BORRAR"):
            return self.accion()
        if self.es_palabra("SINO"):
            # Se reporta y se analiza su bloque igualmente, para no desalinear las llaves
            self.errores.append(self.error("'SINO' sin un 'SI' previo", es.SINO_SIN_SI.codigo))
            self.i += 1
            if self.es(DELIMITADOR, "{"):
                b = self.bloque("Sino (huerfano)")
                b.tipo = "error"
                return b
            raise self.error("se esperaba '{' después de 'SINO'", es.SINO_INCOMPLETO.codigo)
        raise self.error("se esperaba una sentencia (SI o una acción)", es.SENTENCIA_INVALIDA.codigo)

    # -- condicional ::= SI expresion bloque [ parte_sino ] ----------------
    def condicional(self) -> Nodo:
        t = self.palabra("SI", es.SENTENCIA_INVALIDA.codigo)
        cond = self.condicion_segura()
        if not self.es(DELIMITADOR, "{"):
            # p. ej. `SI extension == "jpg" extension == "png" {` (falta Y/O): si la '{'
            # esta mas adelante en la misma linea se salta hasta ella, asi las llaves
            # del bloque no se desalinean y no aparecen errores en cascada
            linea = self.actual.linea
            k = self.i
            while (self.tokens[k].tipo != EOF and self.tokens[k].linea == linea
                   and not (self.tokens[k].tipo == DELIMITADOR and self.tokens[k].lexema in "{};")):
                k += 1
            if self.tokens[k].tipo == DELIMITADOR and self.tokens[k].lexema == "{":
                self.errores.append(self.error("se esperaba Y, O o '{' después de la condición",
                                               es.FALTA_LLAVE_ABRE.codigo))
                self.i = k
        entonces = self.bloque("Entonces")
        nodo = Nodo("Si", [Nodo("Condicion", [cond], tipo="condicion", linea=t.linea), entonces],
                    tipo="si", linea=t.linea)
        if self.es_palabra("SINO"):
            nodo.hijos.append(self.parte_sino())
        return nodo

    def condicion_segura(self) -> Nodo:
        """Analiza la condicion; si falla, salta hasta '{' para seguir con el bloque."""
        try:
            return self.expresion()
        except ErrorSintactico as e:
            self.errores.append(e)
            while not (self.es(EOF) or self.es(DELIMITADOR, "{") or self.es(DELIMITADOR, "}")
                       or self.es(DELIMITADOR, ";") or self.es_palabra("REGLA")):
                self.i += 1
            return Nodo("<condicion invalida>", tipo="error", valor="condicion invalida",
                        linea=e.token.linea)

    # -- parte_sino ::=SINO ( SI expresion bloque [parte_sino] | bloque ) -
    def parte_sino(self) -> Nodo:
        t = self.palabra("SINO", es.SINO_INCOMPLETO.codigo)
        if self.es_palabra("SI"):                          # SINO SI ...
            return Nodo("Sino", [self.condicional()], tipo="sinosi", linea=t.linea)
        if self.es(DELIMITADOR, "{"):                     # SINO { ... }
            b = self.bloque("Sino")
            b.tipo, b.linea = "sino", t.linea
            return b
        raise self.error("se esperaba 'SI' o '{' después de 'SINO'", es.SINO_INCOMPLETO.codigo)

    # -- expresion ::= termino_y { O termino_y } ---------------------------
    def expresion(self) -> Nodo:
        izq = self.termino_y()
        while self.es(OP_LOGICO, "O"):
            t = self.actual
            self.i += 1
            izq = Nodo("O", [izq, self.termino_y()], tipo="logico", valor="O", linea=t.linea)
        return izq

    # -- termino_y ::= comparacion { Y comparacion } -----------------------
    def termino_y(self) -> Nodo:
        izq = self.comparacion()
        while self.es(OP_LOGICO, "Y"):
            t = self.actual
            self.i += 1
            izq = Nodo("Y", [izq, self.comparacion()], tipo="logico", valor="Y", linea=t.linea)
        return izq

    # -- comparacion ::= ATRIBUTO OP_RELACIONAL valor ----------------------
    def comparacion(self) -> Nodo:
        attr = self.consumir(ATRIBUTO, esperado="un atributo (extension, nombre, tamano, antiguedad)",
                             codigo=es.FALTA_ATRIBUTO.codigo)
        op = self.consumir(OP_RELACIONAL, esperado="un operador relacional (==, !=, <, >, <=, >=)",
                           codigo=es.FALTA_OPERADOR.codigo)
        nodo_attr = Nodo(f"Atributo {attr.lexema}", tipo="atributo", valor=attr.lexema,
                         linea=attr.linea)
        return Nodo(op.lexema, [nodo_attr, self.valor()], tipo="relacional",
                    valor=op.lexema, linea=attr.linea)

    # -- valor ::= TEXTO | numero [ UNIDAD ] -------------------------------
    def valor(self) -> Nodo:
        if self.es(TEXTO):
            t = self.consumir(TEXTO)
            return Nodo(f'Texto "{t.lexema}"', tipo="texto", valor=t.lexema, linea=t.linea)
        if self.es(ENTERO) or self.es(REAL):
            num = self.actual
            self.i += 1
            texto = num.lexema
            if self.es(UNIDAD):
                texto += " " + self.consumir(UNIDAD).lexema
            return Nodo(f"Numero {texto}", tipo="numero", valor=texto, linea=num.linea)
        raise self.error("se esperaba un valor (texto o número)", es.FALTA_VALOR.codigo)

    # -- accion -----------------------------------------------------------
    def accion(self) -> Nodo:
        t = self.actual
        self.i += 1
        if t.lexema == "BORRAR":
            self.delim(";", es.FALTA_PUNTO_COMA.codigo)
            return Nodo("Accion BORRAR", tipo="accion", valor="BORRAR", linea=t.linea)
        try:
            arg = self.concat()
        except ErrorSintactico as e:
            # recuperacion local: se descarta el resto de la linea de la accion (hasta ';')
            # para no reportar despues un ';' o una palabra "sobrante" en cascada
            self.errores.append(e)
            while (not self.es(EOF) and self.actual.linea == e.token.linea
                   and not self.es(DELIMITADOR, ";") and not self.es(DELIMITADOR, "}")):
                self.i += 1
            if self.es(DELIMITADOR, ";"):
                self.i += 1
            return Nodo(f"Accion {t.lexema} <argumento invalido>", tipo="error",
                        valor="argumento invalido", linea=t.linea)
        self.delim(";", es.FALTA_PUNTO_COMA.codigo)
        return Nodo(f"Accion {t.lexema}", [arg], tipo="accion", valor=t.lexema, linea=t.linea)

    # -- concat ::= operando { "+" operando } ------------------------------
    def concat(self) -> Nodo:
        izq = self.operando()
        while self.es(OP_ARITMETICO, "+"):
            t = self.actual
            self.i += 1
            izq = Nodo("Concat +", [izq, self.operando()], tipo="concat", valor="+", linea=t.linea)
        return izq

    # -- operando ::= TEXTO | ATRIBUTO | ID --------------------------------
    def operando(self) -> Nodo:
        t = self.actual
        if t.tipo == TEXTO:
            self.i += 1
            return Nodo(f'Texto "{t.lexema}"', tipo="texto", valor=t.lexema, linea=t.linea)
        if t.tipo in (ATRIBUTO, ID):
            self.i += 1
            es_attr = t.tipo == ATRIBUTO
            return Nodo(f"{'Atributo' if es_attr else 'Id'} {t.lexema}",
                        tipo="atributo" if es_attr else "id", valor=t.lexema, linea=t.linea)
        raise self.error("se esperaba un texto, atributo o identificador", es.FALTA_OPERANDO.codigo)


# ---------------------------------------------------------------------------
def analizar(fuente: str, mostrar_tokens=False) -> bool:
    tokens, err_lex = tokenizar(fuente)
    if mostrar_tokens:
        print("=== TOKENS ===")
        for t in tokens:
            print("  ", t)
        print()

    parser = Parser(tokens)
    ast = parser.programa()

    principales, derivados = separar_cascada(err_lex, parser.errores)
    for e in err_lex:
        print(e)
        print(f"      -> {e.sugerencia}")
    for e in principales:
        print(e)
        print(f"      -> {e.sugerencia}")
    if derivados:
        print(f"(+{len(derivados)} error(es) sintactico(s) derivados de errores lexicos, omitidos)")

    if err_lex or parser.errores:
        print(f"\nAnalisis FALLIDO: {len(err_lex)} error(es) lexico(s), "
              f"{len(principales)} error(es) sintactico(s).")
        return False

    print("=== ARBOL SINTACTICO ===")
    ast.imprimir()
    print("\nAnalisis sintactico EXITOSO: el programa es valido.")
    return True


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    ruta = args[0] if args else "prueba.bf"
    with open(ruta, encoding="utf-8") as f:
        ok = analizar(f.read(), mostrar_tokens="-t" in sys.argv)
    sys.exit(0 if ok else 1)
