"""
Analizador sintactico de BugFile (descendente recursivo, LL(1)).

Gramatica (EBNF):

    programa      ::= decl_carpeta { global } { regla } EOF
    decl_carpeta  ::= "CARPETA" ID "=" TEXTO ";"
    global        ::= "VISTA_PREVIA" ";" | "EXCLUIR_CARPETA" TEXTO ";"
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
    accion        ::= ( "MOVER" | "RENOMBRAR" | "COMPRIMIR" ) concat ";"
                    | "COPIAR" concat [ "SIN_SOBRESCRIBIR" ] ";"
                    | ( "BORRAR" | "NORMALIZAR" | "NOMBRE_MINUSCULAS"
                        | "NOMBRE_MAYUSCULAS" ) ";"
    concat        ::= operando { "+" operando }
    operando      ::= TEXTO | ATRIBUTO | ID

Uso:
    python Parser.py                 # analiza prueba.bf
    python Parser.py archivo.bf      # analiza otro archivo
    python Parser.py archivo.bf -t   # muestra tambien los tokens

Los errores que puede reportar estan definidos en Errores.py (CATALOGO_SINTACTICO).
Mientras analiza, el parser llena la tabla de simbolos (Simbolos.py).
"""
import sys
from dataclasses import dataclass, field

from TiposTokens import (
    PALABRA_RESERVADA, OP_LOGICO, UNIDAD, ATRIBUTO, ID, ENTERO, REAL, TEXTO,
    OP_RELACIONAL, OP_ARITMETICO, ASIGNACION, DELIMITADOR, EOF, ACCIONES_CON_ARG,
    ACCIONES_SIN_ARG, INSTRUCCIONES_GLOBALES,
)
from Token import Token
from Lexer import tokenizar
from Errores import ErrorSintactico, separar_cascada   # noqa: F401  (se re-exporta)
import Errores as es
from Simbolos import TablaSimbolos, TipoSimbolo

# categoria de simbolo que registra el argumento de cada accion
SIMBOLO_DE_ACCION = {
    "MOVER": TipoSimbolo.CARPETA_DESTINO,
    "COPIAR": TipoSimbolo.CARPETA_DESTINO,
    "COMPRIMIR": TipoSimbolo.ARCHIVO_COMPRIMIDO,
    "RENOMBRAR": TipoSimbolo.NOMBRE_NUEVO,
}


def texto_expresion(n) -> str:
    """Texto legible de un argumento: "Doc_" + nombre"""
    if n.tipo == "texto":
        return f'"{n.valor}"'
    if n.tipo == "concat":
        return " + ".join(texto_expresion(h) for h in n.hijos)
    return n.valor

# ---------------------------------------------------------------------------
# Nodos del arbol sintactico (AST)
# ---------------------------------------------------------------------------
@dataclass
class Nodo:
    etiqueta: str                                  # texto para imprimir en consola
    hijos: list = field(default_factory=list)
    tipo: str = ""        # programa, carpeta, global, regla, bloque, si, sino, sinosi,
                          # condicion, logico, relacional, atributo, texto, numero, id,
                          # accion, opcion, concat, error
    valor: str = ""       # dato principal del nodo (nombre, operador, literal...)
    linea: int = 0        # linea del codigo fuente donde empieza

    def imprimir(self, prefijo="", ultimo=True, raiz=True):
        conector = "" if raiz else ("└── " if ultimo else "├── ")
        print(prefijo + conector + self.etiqueta)
        nuevo = prefijo if raiz else prefijo + ("    " if ultimo else "│   ")
        for i, h in enumerate(self.hijos):
            h.imprimir(nuevo, i == len(self.hijos) - 1, raiz=False)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0
        self.errores: list[ErrorSintactico] = []
        self.tabla_simbolos = TablaSimbolos()
        self._regla_actual = None        # simbolo de la regla que se esta analizando
        self._carpeta = None             # nombre declarado en CARPETA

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
            if hasta_regla and self.es_palabra(*INSTRUCCIONES_GLOBALES):
                return
            if not hasta_regla:
                if self.es(DELIMITADOR, ";"):
                    self.i += 1
                    return
                if self.es(DELIMITADOR, "}") or self.es_palabra(
                        "SI", *ACCIONES_CON_ARG, *ACCIONES_SIN_ARG):
                    return
            self.i += 1

    # -- programa ::= decl_carpeta { global } { regla } EOF ----------------
    def programa(self) -> Nodo:
        raiz = Nodo("Programa", tipo="programa", linea=1)
        try:
            raiz.hijos.append(self.decl_carpeta())
        except ErrorSintactico as e:
            self.errores.append(e)
            self.sincronizar(hasta_regla=True)

        hay_reglas = False
        while not self.es(EOF):
            if self.es_palabra(*INSTRUCCIONES_GLOBALES):
                if hay_reglas:       # se reporta, pero se analiza igual para no arrastrar errores
                    self.errores.append(self.error(
                        f"'{self.actual.lexema}' debe ir antes de la primera REGLA",
                        es.GLOBAL_FUERA_DE_LUGAR.codigo))
                try:
                    raiz.hijos.append(self.instruccion_global())
                except ErrorSintactico as e:
                    self.errores.append(e)
                    self.sincronizar(hasta_regla=True)
            elif self.es_palabra("REGLA"):
                hay_reglas = True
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
        self._carpeta = nombre.lexema
        self.tabla_simbolos.registrar(nombre.lexema, TipoSimbolo.CARPETA_ORIGEN, nombre.linea,
                                      ruta.lexema)
        self.delim(";", es.FALTA_PUNTO_COMA.codigo)
        return Nodo(f'Carpeta {nombre.lexema} = "{ruta.lexema}"', tipo="carpeta",
                    valor=f'{nombre.lexema} = "{ruta.lexema}"', linea=t.linea)

    # -- global ::= VISTA_PREVIA ";" | EXCLUIR_CARPETA TEXTO ";" -----------
    def instruccion_global(self) -> Nodo:
        t = self.actual
        self.i += 1
        if t.lexema == "VISTA_PREVIA":
            self.delim(";", es.FALTA_PUNTO_COMA.codigo)
            return Nodo("Vista previa", tipo="global", valor=t.lexema, linea=t.linea)
        ruta = self.consumir(TEXTO, esperado="la carpeta a excluir, entre comillas",
                             codigo=es.FALTA_CARPETA_EXCLUIDA.codigo)
        self.tabla_simbolos.registrar(ruta.lexema, TipoSimbolo.CARPETA_EXCLUIDA, ruta.linea,
                                      t.lexema)
        self.delim(";", es.FALTA_PUNTO_COMA.codigo)
        arg = Nodo(f'Texto "{ruta.lexema}"', tipo="texto", valor=ruta.lexema, linea=ruta.linea)
        return Nodo(f'Excluir carpeta "{ruta.lexema}"', [arg], tipo="global", valor=t.lexema,
                    linea=t.linea)

    # -- regla ::= REGLA ID bloque -----------------------------------------
    def regla(self) -> Nodo:
        t = self.palabra("REGLA", es.SE_ESPERABA_REGLA.codigo)
        nombre = self.consumir(ID, esperado="el nombre de la regla",
                               codigo=es.FALTA_NOMBRE_REGLA.codigo)
        self._regla_actual = self.tabla_simbolos.registrar(nombre.lexema, TipoSimbolo.REGLA,
                                                           nombre.linea)
        try:
            cuerpo = self.bloque("Cuerpo")
        finally:
            self._regla_actual = None
        return Nodo(f"Regla {nombre.lexema}", [cuerpo], tipo="regla",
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
        if self.es_palabra(*ACCIONES_CON_ARG, *ACCIONES_SIN_ARG):
            return self.accion()
        if self.es_palabra(*INSTRUCCIONES_GLOBALES):
            raise self.error(f"'{self.actual.lexema}' no puede ir dentro de una regla",
                             es.GLOBAL_FUERA_DE_LUGAR.codigo)
        if self.es_palabra("SIN_SOBRESCRIBIR"):
            raise self.error("'SIN_SOBRESCRIBIR' solo puede ir al final de un COPIAR",
                             es.OPCION_FUERA_DE_COPIAR.codigo)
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
        attr = self.consumir(ATRIBUTO, esperado="un atributo (extension, nombre, tamano, antiguedad, fecha_archivo)",
                             codigo=es.FALTA_ATRIBUTO.codigo)
        op = self.consumir(OP_RELACIONAL, esperado="un operador relacional (==, !=, <, >, <=, >=)",
                           codigo=es.FALTA_OPERADOR.codigo)
        nodo_attr = Nodo(f"Atributo {attr.lexema}", tipo="atributo", valor=attr.lexema,
                         linea=attr.linea)
        val = self.valor()
        self.tabla_simbolos.registrar(attr.lexema, TipoSimbolo.CRITERIO, attr.linea,
                                      f"{op.lexema} {texto_expresion(val)}")
        return Nodo(op.lexema, [nodo_attr, val], tipo="relacional",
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
        if self._regla_actual is not None:
            self._regla_actual.agregar_valor(t.lexema)        # acciones que usa la regla
        if t.lexema in ACCIONES_SIN_ARG:
            self._opcion_fuera_de_copiar()
            self.delim(";", es.FALTA_PUNTO_COMA.codigo)
            return Nodo(f"Accion {t.lexema}", tipo="accion", valor=t.lexema, linea=t.linea)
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
        hijos = [arg]
        if t.lexema == "COPIAR" and self.es_palabra("SIN_SOBRESCRIBIR"):
            op = self.palabra("SIN_SOBRESCRIBIR")
            hijos.append(Nodo(f"Opcion {op.lexema}", tipo="opcion", valor=op.lexema,
                              linea=op.linea))
        self._registrar_argumento(t, arg, " SIN_SOBRESCRIBIR" if len(hijos) > 1 else "")
        self._opcion_fuera_de_copiar()
        self.delim(";", es.FALTA_PUNTO_COMA.codigo)
        return Nodo(f"Accion {t.lexema}", hijos, tipo="accion", valor=t.lexema, linea=t.linea)

    def _opcion_fuera_de_copiar(self) -> None:
        """MOVER "x" SIN_SOBRESCRIBIR; -> se reporta, se descarta la opcion y se sigue."""
        if self.es_palabra("SIN_SOBRESCRIBIR"):
            self.errores.append(self.error(
                "'SIN_SOBRESCRIBIR' solo puede ir una vez, al final de un COPIAR",
                es.OPCION_FUERA_DE_COPIAR.codigo))
            self.i += 1

    def _registrar_argumento(self, accion: Token, arg: Nodo, opcion: str = "") -> None:
        """Tabla de simbolos: destino / archivo / nombre nuevo, y los nombres que usa."""
        nombre = arg.valor if arg.tipo == "texto" else texto_expresion(arg)
        donde = f"{accion.lexema}{opcion}" + (f" (regla {self._regla_actual.nombre})"
                                      if self._regla_actual is not None else "")
        if arg.tipo in ("texto", "concat"):
            self.tabla_simbolos.registrar(nombre, SIMBOLO_DE_ACCION[accion.lexema],
                                          accion.linea, donde)
        operandos = arg.hijos if arg.tipo == "concat" else [arg]
        pendientes = list(operandos)
        while pendientes:                                   # recorre concatenaciones anidadas
            n = pendientes.pop(0)
            if n.tipo == "concat":
                pendientes = n.hijos + pendientes
            elif n.tipo == "atributo":
                self.tabla_simbolos.registrar(n.valor, TipoSimbolo.CRITERIO, n.linea,
                                              f"usado en {accion.lexema}")
            elif n.tipo == "id":
                if n.valor == self._carpeta:
                    self.tabla_simbolos.registrar(n.valor, TipoSimbolo.CARPETA_ORIGEN, n.linea)
                else:
                    self.tabla_simbolos.registrar(n.valor, TipoSimbolo.IDENTIFICADOR, n.linea,
                                                  "no declarado")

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
    print("\n=== TABLA DE SIMBOLOS ===")
    parser.tabla_simbolos.mostrar()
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
