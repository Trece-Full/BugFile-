"""
Errores del compilador BugFile.

Contiene:
  * CATALOGO_LEXICO      - los errores que detecta el Lexer (EL01 ... EL13)
  * CATALOGO_SINTACTICO  - los errores que detecta el Parser (ES01 ... ES19)
  * ErrorLexico / ErrorSintactico - los errores encontrados en un programa,
    cada uno con su codigo, ubicacion y una recomendacion para corregirlo
  * separar_cascada() - aparta los errores sintacticos que solo son
    consecuencia de un error lexico en la misma linea

La interfaz (IDE.py) muestra ambos catalogos completos en las pestanas
"Errores lexicos" y "Errores sintacticos".

Para agregar un error nuevo: se crea su entrada, se agrega al catalogo que
corresponda y se reporta desde el Lexer o el Parser con ese codigo.

Ejecutar  python Errores.py  imprime los dos catalogos.
"""
import difflib
import re
import unicodedata
from dataclasses import dataclass

from TiposTokens import (
    PALABRAS_RESERVADAS, OPERADORES_LOGICOS, UNIDADES, ATRIBUTOS, ACCIONES_SIN_ARG,
    PALABRA_RESERVADA, OP_LOGICO, UNIDAD, ATRIBUTO, ID, ENTERO, REAL, TEXTO,
    OP_RELACIONAL, ASIGNACION, DELIMITADOR, EOF,
)


# #############################################################################
#  ERRORES LEXICOS
# #############################################################################

@dataclass(frozen=True)
class TipoErrorLexico:
    codigo: str        # identificador corto, p. ej. "EL01"
    nombre: str        # nombre del error
    mensaje: str       # plantilla del mensaje; {lexema} se reemplaza por el texto encontrado
    descripcion: str   # explicacion de cuando ocurre
    ejemplo: str       # ejemplo de codigo que lo provoca
    corregir: str      # recomendacion general para corregirlo


# --- simbolos -------------------------------------------------------------
CARACTER_INVALIDO = TipoErrorLexico(
    codigo="EL01",
    nombre="Carácter inválido",
    mensaje="carácter inválido '{lexema}'",
    descripcion="Símbolo que no pertenece al alfabeto de BugFile "
                "(solo se aceptan letras, dígitos, comillas, # = < > ! + { } ;).",
    ejemplo='SI tamano > 10 @ {',
    corregir='Elimina el símbolo o cámbialo por uno válido (= == != < > <= >= + { } ;).',
)

OPERADOR_INCOMPLETO = TipoErrorLexico(
    codigo="EL02",
    nombre="Operador incompleto",
    mensaje="operador incompleto '{lexema}': se esperaba '!='",
    descripcion="El signo ! solo es válido como parte del operador != (distinto de).",
    ejemplo='SI extension ! "pdf" {',
    corregir='Escribe != (distinto de) en lugar de ! solo.',
)

# --- palabras -------------------------------------------------------------
PALABRA_DESCONOCIDA = TipoErrorLexico(
    codigo="EL03",
    nombre="Palabra en mayúsculas desconocida",
    mensaje="palabra en mayúsculas desconocida '{lexema}'",
    descripcion="Palabra en mayúsculas que no es palabra reservada, "
                "operador lógico (Y, O) ni unidad (KB, MB, GB).",
    ejemplo='MOVERR "Imagenes";',
    corregir='Revisa la ortografía: usa una palabra reservada, Y, O, KB, MB o GB.',
)

MAYUSCULAS_MEZCLADAS = TipoErrorLexico(
    codigo="EL04",
    nombre="Mayúsculas y minúsculas mezcladas",
    mensaje="palabra con mayúsculas y minúsculas mezcladas '{lexema}'",
    descripcion="Las palabras reservadas van todas en mayúsculas y los "
                "identificadores/atributos todos en minúsculas; no se pueden mezclar.",
    ejemplo='Mover "Imagenes";',
    corregir='Palabras reservadas TODO en mayúsculas (MOVER); identificadores todo en minúsculas (mi_archivo).',
)

LETRA_NO_PERMITIDA = TipoErrorLexico(
    codigo="EL05",
    nombre="Letra no permitida (acento o ñ)",
    mensaje="letra no permitida en '{lexema}' (no se aceptan acentos ni ñ)",
    descripcion="Palabra fuera de comillas que contiene acentos, ñ u otras letras "
                "que no son del alfabeto inglés.",
    ejemplo='SI tamaño > 10 MB {',
    corregir='Quita los acentos y cambia ñ por n (tamaño → tamano). Dentro de comillas sí se permiten.',
)

INICIO_GUION_BAJO = TipoErrorLexico(
    codigo="EL06",
    nombre="Identificador inicia con guion bajo",
    mensaje="identificador no puede iniciar con '_': '{lexema}'",
    descripcion="Un identificador debe comenzar con una letra minúscula; "
                "el guion bajo solo se permite después de la primera letra.",
    ejemplo='CARPETA _origen = "C:/Descargas";',
    corregir='Empieza el identificador con una letra minúscula (_origen → origen).',
)

# --- numeros --------------------------------------------------------------
REAL_INCOMPLETO = TipoErrorLexico(
    codigo="EL07",
    nombre="Número real incompleto",
    mensaje="número real incompleto '{lexema}': falta la parte decimal",
    descripcion="Número que termina en punto sin dígitos después.",
    ejemplo='SI tamano > 1. GB {',
    corregir='Agrega los decimales (1. → 1.0) o quita el punto (1. → 1).',
)

NUMERO_VARIOS_PUNTOS = TipoErrorLexico(
    codigo="EL08",
    nombre="Número con varios puntos",
    mensaje="número mal formado '{lexema}': tiene más de un punto decimal",
    descripcion="Un número real solo puede tener un punto decimal.",
    ejemplo='SI tamano > 1.5.2 GB {',
    corregir='Deja un solo punto decimal (1.5.2 → 1.5).',
)

NUMERO_CON_LETRAS = TipoErrorLexico(
    codigo="EL09",
    nombre="Número seguido de letras",
    mensaje="número mal formado '{lexema}': un número no puede llevar letras pegadas",
    descripcion="Dígitos seguidos de letras minúsculas o _. Las unidades van "
                "en mayúsculas (KB, MB, GB).",
    ejemplo='SI tamano > 10mb {',
    corregir='Separa el número de la unidad y escríbela en mayúsculas (10mb → 10 MB).',
)

# --- textos ---------------------------------------------------------------
TEXTO_SIN_CERRAR = TipoErrorLexico(
    codigo="EL10",
    nombre="Texto sin cerrar",
    mensaje="texto sin cerrar: falta la comilla de cierre",
    descripcion='Cadena que abre con comillas (") y llega al final de la línea '
                "o del archivo sin la comilla de cierre.",
    ejemplo='MOVER "Imagenes;',
    corregir='Agrega la comilla de cierre " antes del final de la línea.',
)

FALTA_COMILLA_APERTURA = TipoErrorLexico(
    codigo="EL11",
    nombre="Falta la comilla de apertura",
    mensaje="falta la comilla de apertura en '{lexema}'",
    descripcion='Texto que termina con comillas (") pero no empieza con ellas.',
    ejemplo='MOVER Documentos";',
    corregir='Agrega la comilla de apertura: MOVER "Documentos";',
)

TEXTO_SIN_COMILLAS = TipoErrorLexico(
    codigo="EL12",
    nombre="Texto sin comillas",
    mensaje="texto sin comillas '{lexema}'",
    descripcion="Ruta o nombre de archivo escrito sin comillas (contiene / o : o una extensión como .zip).",
    ejemplo="COMPRIMIR Viejos.zip;",
    corregir='Escribe el texto entre comillas dobles: "Viejos.zip"',
)

COMILLA_SOBRANTE = TipoErrorLexico(
    codigo="EL13",
    nombre="Comilla sobrante",
    mensaje="comilla sobrante",
    descripcion="Comilla de más después de un texto que ya estaba cerrado.",
    ejemplo='MOVER "Imagenes"";',
    corregir='Elimina la comilla de más: MOVER "Imagenes";',
)

# Lista completa, en el orden en que se muestra en la interfaz
CATALOGO_LEXICO = [
    CARACTER_INVALIDO, OPERADOR_INCOMPLETO,
    PALABRA_DESCONOCIDA, MAYUSCULAS_MEZCLADAS, LETRA_NO_PERMITIDA, INICIO_GUION_BAJO,
    REAL_INCOMPLETO, NUMERO_VARIOS_PUNTOS, NUMERO_CON_LETRAS,
    TEXTO_SIN_CERRAR, FALTA_COMILLA_APERTURA, TEXTO_SIN_COMILLAS, COMILLA_SOBRANTE,
]

POR_CODIGO_LEXICO = {t.codigo: t for t in CATALOGO_LEXICO}


# ---------------------------------------------------------------------------
# Recomendaciones especificas para cada error encontrado
# ---------------------------------------------------------------------------
_SIMBOLOS = {
    "&": "Para 'y' lógico usa la palabra Y.",
    "|": "Para 'o' lógico usa la palabra O.",
    "(": "BugFile no usa paréntesis; quítalo.",
    ")": "BugFile no usa paréntesis; quítalo.",
    ":": "¿Querías asignar? Usa = en lugar de :",
    ",": "Las condiciones se unen con Y / O, no con comas.",
    "-": "Solo existe el operador +; quita el -.",
    ".": "El punto solo va dentro de un número real (1.5) o de un texto.",
    "'": 'Los textos van entre comillas dobles: "texto".',
    "[": "Usa llaves { } para los bloques.",
    "]": "Usa llaves { } para los bloques.",
}


def vocabulario_mayus():
    return sorted(PALABRAS_RESERVADAS | OPERADORES_LOGICOS | UNIDADES)


def sin_acentos(texto):
    texto = texto.replace("ñ", "n").replace("Ñ", "N")
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c) and c.isascii())


def a_minusculas(lex):
    """miArchivo -> mi_archivo"""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", lex).lower()


def sugerir_lexico(codigo, lexema):
    """Devuelve una recomendacion concreta para corregir el error encontrado."""
    tipo = POR_CODIGO_LEXICO.get(codigo)
    if tipo is None:
        return ""
    lex = lexema or ""
    vocab = vocabulario_mayus()

    if codigo == "EL01":
        return _SIMBOLOS.get(lex, f"Elimina '{lex}'; no es un símbolo de BugFile.")
    if codigo == "EL02":
        return "Cámbialo por != si querías decir 'distinto de'."
    if codigo == "EL03":
        parecidas = difflib.get_close_matches(lex, vocab, n=2, cutoff=0.6)
        if parecidas:
            return "¿Quisiste decir " + " o ".join(parecidas) + "?"
        return "Palabras válidas en mayúsculas: " + ", ".join(vocab) + "."
    if codigo == "EL04":
        if lex.upper() in vocab:
            return f"Escríbelo todo en mayúsculas: {lex.upper()}"
        parecidas = difflib.get_close_matches(lex.upper(), vocab, n=1, cutoff=0.75)
        if parecidas:
            return f"¿Quisiste decir {parecidas[0]}? (todo en mayúsculas)"
        return f"Si es un identificador, escríbelo en minúsculas: {a_minusculas(lex)}"
    if codigo == "EL05":
        limpio = sin_acentos(lex)
        return f"Escríbelo sin acentos ni ñ: {limpio}" if limpio else "Usa solo letras sin acento."
    if codigo == "EL06":
        resto = lex.lstrip("_")
        return f"Quita el guion bajo inicial: {resto}" if resto else "Empieza con una letra minúscula."
    if codigo == "EL07":
        return f"Escribe {lex}0 o {lex[:-1]}"
    if codigo == "EL08":
        partes = lex.split(".")
        return f"Deja un solo punto decimal, por ejemplo {partes[0]}.{partes[1]}"
    if codigo == "EL09":
        m = re.match(r"([0-9.]+)(.*)", lex)
        num, letras = (m.group(1), m.group(2)) if m else (lex, "")
        if letras.upper() in {"KB", "MB", "GB"}:
            return f"Escribe la unidad en mayúsculas y separada: {num} {letras.upper()}"
        return f"Separa el número de la palabra: {num} {letras}"
    if codigo == "EL10":
        return f'Agrega la comilla de cierre: {lex.rstrip()}"'
    if codigo == "EL11":
        return f'Agrega la comilla de apertura: "{lex}'
    if codigo == "EL12":
        return f'Escríbelo entre comillas dobles: "{lex}"'
    return tipo.corregir


# #############################################################################
#  ERRORES SINTACTICOS
# #############################################################################

@dataclass(frozen=True)
class TipoErrorSintactico:
    codigo: str        # identificador corto, p. ej. "ES01"
    nombre: str        # nombre del error
    descripcion: str   # cuando ocurre
    ejemplo: str       # codigo que lo provoca
    corregir: str      # recomendacion general


# --- declaracion de carpeta -------------------------------------------------
FALTA_CARPETA = TipoErrorSintactico(
    "ES01", "Falta la declaración CARPETA",
    "Todo programa debe comenzar con la declaración de la carpeta a organizar.",
    'REGLA fotos { ... }   (sin CARPETA antes)',
    'Empieza el programa con: CARPETA origen = "C:/ruta";')

FALTA_NOMBRE_CARPETA = TipoErrorSintactico(
    "ES02", "Falta el nombre de la carpeta",
    "Después de CARPETA debe ir un identificador en minúsculas.",
    'CARPETA = "C:/Descargas";',
    'Agrega un nombre: CARPETA origen = "...";')

FALTA_ASIGNACION = TipoErrorSintactico(
    "ES03", "Falta '=' en CARPETA",
    "El nombre de la carpeta y su ruta se separan con =.",
    'CARPETA origen "C:/Descargas";',
    "Escribe = entre el nombre y la ruta.")

FALTA_RUTA = TipoErrorSintactico(
    "ES04", "Falta la ruta de la carpeta",
    "Después de = debe ir la ruta de la carpeta como texto entre comillas.",
    "CARPETA origen = C:/Descargas;",
    'Escribe la ruta entre comillas dobles: "C:/Descargas"')

FALTA_PUNTO_COMA = TipoErrorSintactico(
    "ES05", "Falta ';'",
    "La declaración CARPETA, las instrucciones globales y cada acción (MOVER, COPIAR, ...) "
    "terminan con punto y coma.",
    'MOVER "Imagenes"',
    "Agrega ; al final de la instrucción.")

# --- reglas y bloques -------------------------------------------------------
SE_ESPERABA_REGLA = TipoErrorSintactico(
    "ES06", "Se esperaba REGLA",
    "Fuera de una regla solo puede haber reglas; las sentencias van dentro de REGLA { }.",
    'MOVER "Imagenes";   (fuera de una REGLA)',
    "Encierra las sentencias en: REGLA nombre { ... }")

FALTA_NOMBRE_REGLA = TipoErrorSintactico(
    "ES07", "Falta el nombre de la regla",
    "Después de REGLA debe ir un identificador en minúsculas.",
    "REGLA { ... }",
    "Agrega un nombre: REGLA mi_regla { ... }")

FALTA_LLAVE_ABRE = TipoErrorSintactico(
    "ES08", "Falta '{'",
    "Las reglas y los bloques de SI / SINO se abren con {.",
    'SI extension == "jpg"  MOVER "Imagenes"; }',
    "Agrega { para abrir el bloque.")

FALTA_LLAVE_CIERRA = TipoErrorSintactico(
    "ES09", "Falta '}'",
    "Cada { debe tener su } de cierre antes de la siguiente REGLA o del fin del archivo.",
    'REGLA fotos { MOVER "Imagenes";',
    "Agrega } para cerrar el bloque.")

# --- sentencias ---------------------------------------------------------------
SENTENCIA_INVALIDA = TipoErrorSintactico(
    "ES10", "Sentencia inválida",
    "Dentro de un bloque solo se permite SI o una acción (MOVER, COPIAR, RENOMBRAR, "
    "BORRAR, COMPRIMIR, NORMALIZAR, NOMBRE_MINUSCULAS, NOMBRE_MAYUSCULAS).",
    'REGLA fotos { "Imagenes"; }',
    "Empieza la línea con SI o con una acción.")

SINO_SIN_SI = TipoErrorSintactico(
    "ES11", "SINO sin SI",
    "SINO solo puede ir justo después del bloque } de un SI.",
    'REGLA a { SINO { BORRAR; } }',
    "Coloca SINO inmediatamente después de la } de un SI.")

SINO_INCOMPLETO = TipoErrorSintactico(
    "ES12", "SINO incompleto",
    "Después de SINO debe ir un bloque { } u otro SI.",
    'SINO BORRAR;',
    "Escribe SINO { ... } o SINO SI condición { ... }")

# --- condiciones ----------------------------------------------------------------
FALTA_ATRIBUTO = TipoErrorSintactico(
    "ES13", "Falta el atributo en la condición",
    "Cada comparación empieza con un atributo: extension, nombre, tamano, antiguedad "
    "o fecha_archivo.",
    'SI == "jpg" {',
    "Empieza la comparación con un atributo, p. ej.: extension == \"jpg\"")

FALTA_OPERADOR = TipoErrorSintactico(
    "ES14", "Falta el operador relacional",
    "Entre el atributo y el valor debe ir ==, !=, <, >, <= o >=.",
    'SI extension "jpg" {',
    "Agrega un operador: extension == \"jpg\"")

FALTA_VALOR = TipoErrorSintactico(
    "ES15", "Falta el valor de la comparación",
    "Después del operador debe ir un texto entre comillas o un número (con unidad opcional).",
    'SI tamano > {',
    "Agrega un valor: tamano > 10 MB  o  extension == \"pdf\"")

FALTA_OPERANDO = TipoErrorSintactico(
    "ES16", "Falta el argumento de la acción",
    "MOVER, COPIAR, RENOMBRAR y COMPRIMIR necesitan un texto, atributo o identificador "
    "(también después de cada +).",
    'MOVER ;',
    'Agrega el destino: MOVER "Imagenes";')

# --- instrucciones nuevas -------------------------------------------------------
GLOBAL_FUERA_DE_LUGAR = TipoErrorSintactico(
    "ES17", "Instrucción global fuera de lugar",
    "VISTA_PREVIA y EXCLUIR_CARPETA van después de CARPETA y antes de la primera REGLA.",
    'REGLA a { VISTA_PREVIA; }',
    "Mueve la instrucción debajo de la línea CARPETA.")

OPCION_FUERA_DE_COPIAR = TipoErrorSintactico(
    "ES18", "SIN_SOBRESCRIBIR fuera de lugar",
    "SIN_SOBRESCRIBIR solo es válida una vez, al final de una acción COPIAR.",
    'MOVER "Docs" SIN_SOBRESCRIBIR;',
    'Úsala así: COPIAR "Respaldo" SIN_SOBRESCRIBIR;')

FALTA_CARPETA_EXCLUIDA = TipoErrorSintactico(
    "ES19", "Falta la carpeta a excluir",
    "Después de EXCLUIR_CARPETA debe ir el nombre de la carpeta como texto entre comillas.",
    'EXCLUIR_CARPETA ;',
    'Escribe la carpeta: EXCLUIR_CARPETA "Importante";')

# Lista completa, en el orden en que se muestra en la interfaz
CATALOGO_SINTACTICO = [
    FALTA_CARPETA, FALTA_NOMBRE_CARPETA, FALTA_ASIGNACION, FALTA_RUTA, FALTA_PUNTO_COMA,
    SE_ESPERABA_REGLA, FALTA_NOMBRE_REGLA, FALTA_LLAVE_ABRE, FALTA_LLAVE_CIERRA,
    SENTENCIA_INVALIDA, SINO_SIN_SI, SINO_INCOMPLETO,
    FALTA_ATRIBUTO, FALTA_OPERADOR, FALTA_VALOR, FALTA_OPERANDO,
    GLOBAL_FUERA_DE_LUGAR, OPCION_FUERA_DE_COPIAR, FALTA_CARPETA_EXCLUIDA,
]

POR_CODIGO_SINTACTICO = {t.codigo: t for t in CATALOGO_SINTACTICO}

ACCIONES = ["MOVER", "COPIAR", "RENOMBRAR", "BORRAR", "COMPRIMIR",
            "NORMALIZAR", "NOMBRE_MINUSCULAS", "NOMBRE_MAYUSCULAS"]
EJEMPLO_ACCION = {
    "MOVER": 'MOVER "Imagenes";',
    "COPIAR": 'COPIAR "Respaldo";',
    "RENOMBRAR": 'RENOMBRAR "Doc_" + nombre;',
    "COMPRIMIR": 'COMPRIMIR "Archivo.zip";',
    "BORRAR": "BORRAR;",
    "NORMALIZAR": "NORMALIZAR;",
    "NOMBRE_MINUSCULAS": "NOMBRE_MINUSCULAS;",
    "NOMBRE_MAYUSCULAS": "NOMBRE_MAYUSCULAS;",
}
OPERANDOS = (TEXTO, ID, ATRIBUTO)


# ---------------------------------------------------------------------------
# Recomendaciones especificas para cada error encontrado
# ---------------------------------------------------------------------------
def _es(t, tipo, lexema=None):
    return t is not None and t.tipo == tipo and (lexema is None or t.lexema == lexema)


def _parecida(lex, opciones, corte=0.6):
    m = difflib.get_close_matches(lex, opciones, n=1, cutoff=corte)
    return m[0] if m else None


def sugerir_sintactico(error):
    """Recomendacion concreta segun el error, el token encontrado y el anterior."""
    tipo = POR_CODIGO_SINTACTICO.get(error.codigo)
    if tipo is None:
        return ""
    t, prev = error.token, error.previo
    cod = error.codigo
    lex = t.lexema

    if cod == "ES01":
        if _es(t, PALABRA_RESERVADA, "REGLA"):
            return 'Antes de la primera REGLA escribe: CARPETA origen = "C:/ruta";'
        return tipo.corregir
    if cod == "ES02":
        if _es(t, ATRIBUTO):
            return f"'{lex}' es un atributo reservado; usa otro nombre, p. ej. origen."
        return tipo.corregir
    if cod == "ES03":
        if _es(t, OP_RELACIONAL, "=="):
            return "Para asignar se usa un solo =, no ==."
        return tipo.corregir
    if cod == "ES04":
        if t.tipo in (ID, ATRIBUTO, PALABRA_RESERVADA):
            return f'La ruta va entre comillas dobles: "{lex}"'
        return tipo.corregir
    if cod == "ES05":
        if prev is None:
            return tipo.corregir
        misma_linea = t.tipo != EOF and t.linea == prev.linea
        if (prev.tipo == PALABRA_RESERVADA and misma_linea
                and prev.lexema in ACCIONES_SIN_ARG | {"VISTA_PREVIA"}):
            return f"{prev.lexema} no lleva argumento: escribe solo {prev.lexema};"
        if misma_linea and prev.tipo in OPERANDOS and t.tipo in OPERANDOS:
            return (f"¿Falta + para unir los textos? {_mostrar(prev)} + {_mostrar(t)}  "
                    f"(o agrega ; después de {_mostrar(prev)})")
        if misma_linea and t.tipo == PALABRA_RESERVADA:
            return f"Agrega ; antes de {lex}: cada acción termina con ; (una por línea)."
        return f"Agrega ; después de {_mostrar(prev)} (línea {prev.linea})."
    if cod == "ES06":
        if _es(t, DELIMITADOR, "}"):
            return "Sobra una }; elimínala o revisa que cada { tenga una sola }."
        if t.tipo == PALABRA_RESERVADA:
            return f"'{lex}' debe ir dentro de una regla: REGLA nombre {{ {lex} ... }}"
        return tipo.corregir
    if cod == "ES07":
        if _es(t, DELIMITADOR, "{"):
            return "Escribe el nombre entre REGLA y {: REGLA mi_regla {"
        if t.tipo == TEXTO:
            return f"El nombre de la regla no lleva comillas: REGLA {lex.lower().replace(' ', '_')} {{"
        return tipo.corregir
    if cod == "ES08":
        if (prev is not None and t.tipo == ATRIBUTO and t.linea == prev.linea
                and prev.tipo in (TEXTO, ENTERO, REAL, UNIDAD)):
            return (f"¿Falta Y u O para unir las comparaciones? "
                    f"{_mostrar(prev)} Y {lex} ...  o  {_mostrar(prev)} O {lex} ...")
        if prev is not None and t.tipo != EOF and t.linea == prev.linea:
            return f"Falta {{ antes de {_mostrar(t)} (o, si es una condición, falta Y / O)."
        if prev is not None:
            return f"Agrega {{ después de '{_mostrar(prev)}' (línea {prev.linea})."
        return tipo.corregir
    if cod == "ES09":
        linea = f" que abriste en la línea {error.dato}" if error.dato else ""
        if _es(t, PALABRA_RESERVADA, "REGLA"):
            return f"Agrega }} antes de esta REGLA para cerrar el bloque{linea}."
        return f"Agrega }} al final para cerrar el bloque{linea}."
    if cod == "ES10":
        if t.tipo in (ID, ATRIBUTO):
            p = _parecida(lex.upper(), ACCIONES + ["SI", "SINO"])
            if p:
                return f"¿Quisiste decir {p}? Las acciones se escriben en mayúsculas."
        if t.tipo == TEXTO:
            return f'Falta la acción antes del texto, p. ej.: MOVER "{lex}";'
        if _es(t, DELIMITADOR, ";"):
            return "Sobra este ; — elimínalo."
        if _es(t, PALABRA_RESERVADA, "CARPETA"):
            return "CARPETA solo puede declararse una vez, al inicio del programa."
        return tipo.corregir
    if cod == "ES11":
        if prev is not None and _es(prev, DELIMITADOR, ";"):
            return "SINO debe ir después de la } de un SI, no después de una acción."
        return tipo.corregir
    if cod == "ES12":
        if t.tipo == PALABRA_RESERVADA and t.lexema in ACCIONES:
            return f"Encierra la acción en llaves: SINO {{ {lex} ... }}"
        return tipo.corregir
    if cod == "ES13":
        sig = error.siguientes
        if (t.tipo in (TEXTO, ENTERO, REAL) and len(sig) >= 2
                and sig[0].tipo == OP_RELACIONAL and sig[1].tipo == ATRIBUTO):
            return (f"El atributo va primero: {sig[1].lexema} {sig[0].lexema} {_mostrar(t)}")
        if t.tipo in (TEXTO, ENTERO, REAL):
            return f"La comparación empieza con un atributo, p. ej.: extension == {_mostrar(t)}"
        if prev is not None and prev.tipo == OP_LOGICO:
            return (f"Después de {prev.lexema} falta otra comparación completa, "
                    f'p. ej.: {prev.lexema} extension == "png"')
        if _es(t, DELIMITADOR, "{"):
            return 'La condición está vacía; escribe una, p. ej.: SI extension == "pdf" {'
        if t.tipo in (ID, PALABRA_RESERVADA):
            p = _parecida(lex.lower(), sorted(ATRIBUTOS))
            if p:
                return (f"¿Quisiste decir {p}? Atributos: extension, nombre, tamano, "
                        "antiguedad, fecha_archivo.")
        return tipo.corregir
    if cod == "ES14":
        if _es(t, ASIGNACION):
            return "Para comparar se usa == (doble igual), no =."
        if t.tipo in (TEXTO, ENTERO, REAL):
            return f"Agrega un operador antes de {_mostrar(t)}, p. ej. =="
        return tipo.corregir
    if cod == "ES15":
        if _es(t, UNIDAD):
            return f"Falta el número antes de la unidad, p. ej.: 10 {lex}"
        if t.tipo in (ID, ATRIBUTO):
            return f'Los textos van entre comillas dobles: "{lex}"'
        if _es(t, DELIMITADOR, "{"):
            return "Escribe el valor antes de {, p. ej.: tamano > 10 MB {"
        return tipo.corregir
    if cod == "ES16":
        accion = _accion_previa(prev)
        ejemplo = EJEMPLO_ACCION.get(accion, 'MOVER "Destino";')
        if lex == "SIN_SOBRESCRIBIR":
            return 'Falta el destino antes de la opción: COPIAR "Respaldo" SIN_SOBRESCRIBIR;'
        if prev is not None and prev.lexema == "+":
            return "Después de + falta otro texto, atributo o identificador (o quita el +)."
        if t.tipo in (ENTERO, REAL):
            return f'Escribe el valor como texto: {accion or "MOVER"} "{lex}";'
        if t.tipo == EOF or (prev is not None and t.linea > prev.linea):
            return f"A {accion or 'la acción'} le falta el argumento y el ;. Ejemplo: {ejemplo}"
        if _es(t, DELIMITADOR, ";"):
            return f"Falta el argumento antes del ;. Ejemplo: {ejemplo}"
        if t.tipo == PALABRA_RESERVADA:
            return (f"{lex} es una palabra reservada; si es un nombre, ponlo entre comillas: "
                    f'{accion or "MOVER"} "{lex.capitalize()}";')
        return f"{accion or 'La acción'} necesita un texto, atributo o identificador. Ejemplo: {ejemplo}"
    return tipo.corregir


def _accion_previa(prev):
    if prev is not None and prev.tipo == PALABRA_RESERVADA and prev.lexema in EJEMPLO_ACCION:
        return prev.lexema
    return None


def _mostrar(t):
    if t.tipo == TEXTO:
        return f'"{t.lexema}"'
    if t.tipo == EOF:
        return "fin de archivo"
    return t.lexema


# #############################################################################
#  ERRORES ENCONTRADOS EN UN PROGRAMA
# #############################################################################

@dataclass
class ErrorLexico:
    mensaje: str
    linea: int
    columna: int
    lexema: str = ""          # texto que provoco el error
    codigo: str = ""          # codigo del catalogo (CATALOGO_LEXICO)
    ancho: int = 0            # caracteres a senalar en el editor (0 = largo del lexema)
    nota: str = ""            # recomendacion calculada con el contexto de la linea

    @property
    def tipo(self):
        return POR_CODIGO_LEXICO.get(self.codigo)

    @property
    def sugerencia(self):
        return self.nota or sugerir_lexico(self.codigo, self.lexema)

    @property
    def largo(self):
        if self.ancho:
            return self.ancho
        return max(1, len(self.lexema.splitlines()[0]) if self.lexema else 1)

    def __str__(self):
        return f"[Error lexico {self.codigo}] linea {self.linea}, col {self.columna}: {self.mensaje}"


class ErrorSintactico(Exception):
    def __init__(self, mensaje, token, codigo="", previo=None, dato=None,
                 siguientes=()):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.token = token        # token donde se detecto el error
        self.codigo = codigo      # codigo del catalogo (CATALOGO_SINTACTICO)
        self.previo = previo      # ultimo token valido antes del error
        self.dato = dato          # informacion extra (p. ej. linea de la '{' sin cerrar)
        self.siguientes = list(siguientes)   # tokens que vienen despues (contexto)

    @property
    def tipo(self):
        return POR_CODIGO_SINTACTICO.get(self.codigo)

    @property
    def sugerencia(self):
        return sugerir_sintactico(self)

    @property
    def ubicacion(self):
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
SENALAR_PREVIO = {"ES02", "ES03", "ES04", "ES05", "ES07", "ES08", "ES14", "ES15", "ES16", "ES19"}


def separar_cascada(err_lex, err_sin):
    """Separa los errores sintacticos que casi seguro son consecuencia de un error
    lexico en la misma linea (se corrigen solos al arreglar el lexico).
    Devuelve (principales, derivados)."""
    lineas = {e.linea for e in err_lex}
    principales = [e for e in err_sin if e.ubicacion.linea not in lineas]
    derivados = [e for e in err_sin if e.ubicacion.linea in lineas]
    return principales, derivados


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for titulo, catalogo in (("lexicos", CATALOGO_LEXICO), ("sintacticos", CATALOGO_SINTACTICO)):
        print(f"=== Catalogo de errores {titulo} de BugFile ({len(catalogo)} errores) ===\n")
        for t in catalogo:
            print(f"{t.codigo}  {t.nombre}")
            print(f"      {t.descripcion}")
            print(f"      Corregir: {t.corregir}")
            print(f"      Ejemplo: {t.ejemplo}\n")
