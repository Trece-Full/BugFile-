"""
Tipos de token y tablas de lexemas reservados de BugFile
(seccion 3 del documento).
"""

PALABRAS_RESERVADAS = {
    "CARPETA", "REGLA", "SI", "SINO",
    "MOVER", "COPIAR", "RENOMBRAR", "BORRAR", "COMPRIMIR",
    "NORMALIZAR", "NOMBRE_MINUSCULAS", "NOMBRE_MAYUSCULAS",
    "SIN_SOBRESCRIBIR", "VISTA_PREVIA", "EXCLUIR_CARPETA",
}
OPERADORES_LOGICOS = {"Y", "O"}
UNIDADES = {"KB", "MB", "GB"}
ATRIBUTOS = {"extension", "nombre", "tamano", "antiguedad", "fecha_archivo"}

# Tipos de token
PALABRA_RESERVADA = "PALABRA_RESERVADA"
OP_LOGICO = "OP_LOGICO"
UNIDAD = "UNIDAD"
ATRIBUTO = "ATRIBUTO"
ID = "ID"
ENTERO = "ENTERO"
REAL = "REAL"
TEXTO = "TEXTO"
OP_RELACIONAL = "OP_RELACIONAL"
OP_ARITMETICO = "OP_ARITMETICO"
ASIGNACION = "ASIGNACION"
DELIMITADOR = "DELIMITADOR"
EOF = "EOF"

# Acciones que llevan argumento y acciones que no
ACCIONES_CON_ARG = {"MOVER", "COPIAR", "RENOMBRAR", "COMPRIMIR"}
ACCIONES_SIN_ARG = {"BORRAR", "NORMALIZAR", "NOMBRE_MINUSCULAS", "NOMBRE_MAYUSCULAS"}

# Instrucciones globales (van despues de CARPETA y antes de la primera REGLA)
INSTRUCCIONES_GLOBALES = {"VISTA_PREVIA", "EXCLUIR_CARPETA"}
