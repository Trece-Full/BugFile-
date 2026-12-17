"""Pruebas de regresion de los diagnosticos de BugFile (lexico + sintactico + cascadas).

Ejecutar:  python pruebas_diagnosticos.py
"""
import os
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
from Lexer import tokenizar
from Parser import Parser, separar_cascada

C = 'CARPETA origen = "C:/x";\n'


def diag(src):
    toks, el = tokenizar(src)
    p = Parser(toks)
    p.programa()
    sin, der = separar_cascada(el, p.errores)
    return el, sin, der, toks


# (codigo, fuente, (linea, col) esperada, texto que debe aparecer en la sugerencia)
CASOS = [
    # --- casos del enunciado ---
    ("EL11", C + 'REGLA a {\n    MOVER Documentos";\n}', (3, 11), 'MOVER "Documentos";'),
    ("EL10", C + 'REGLA a {\n    MOVER "Documentos;\n}', (3, 11), 'MOVER "Documentos";'),
    ("ES16", C + 'REGLA a {\n    MOVER\n}', (3, 5), 'MOVER "Imagenes";'),
    # --- similares ---
    ("EL11", C + 'REGLA a {\n    MOVER Mis Documentos";\n}', (3, 11), '"Mis Documentos"'),
    ("EL11", C + 'REGLA a {\n    MOVER C:/Docs";\n}', (3, 11), 'MOVER "C:/Docs";'),
    ("EL12", C + 'REGLA a {\n    COMPRIMIR Viejos.zip;\n}', (3, 15), 'COMPRIMIR "Viejos.zip";'),
    ("EL12", 'CARPETA origen = C:/Descargas;\nREGLA a { BORRAR; }', (1, 18), '"C:/Descargas"'),
    ("EL13", C + 'REGLA a {\n    MOVER "Docs"";\n}', (3, 17), 'MOVER "Docs";'),
    ("EL10", C + 'REGLA a {\n    SI extension == "jpg {\n        BORRAR;\n    }\n}', (3, 21), '"jpg" {'),
    ("EL04", C + 'REGLA a {\n    MOVER Documentos;\n}', (3, 11), 'MOVER "Documentos";'),
    ("EL03", C + 'REGLA a {\n    MOVER DOCUMENTOS;\n}', (3, 11), 'MOVER "DOCUMENTOS";'),
    ("EL04", C + 'REGLA a {\n    Mover "x";\n}', (3, 5), "MOVER"),
    ("ES05", C + 'REGLA a {\n    MOVER "a" "b";\n}', (3, 15), '"a" + "b"'),
    ("ES05", C + 'REGLA a {\n    BORRAR "x";\n}', (3, 12), "BORRAR no lleva argumento"),
    ("ES05", C + 'REGLA a {\n    MOVER "x"\n}', (3, 11), 'después de "x"'),
    ("ES13", C + 'REGLA a {\n    SI "jpg" == extension { BORRAR; }\n}', (3, 8), 'extension == "jpg"'),
    ("ES08", C + 'REGLA a {\n    SI extension == "jpg" extension == "png" {\n        BORRAR;\n    }\n}',
     (3, 27), "Y u O"),
    ("ES16", C + 'REGLA a {\n    MOVER ;\n}', (3, 11), "antes del ;"),
    ("ES16", C + 'REGLA a {\n    RENOMBRAR "x" + ;\n}', (3, 21), "Después de +"),
    ("ES16", C + 'REGLA a {\n    MOVER REGLA;\n    BORRAR;\n}', (3, 11), 'MOVER "Regla";'),
]

fallos = 0
for cod, src, (lin, col), texto in CASOS:
    el, sin, der, _ = diag(src)
    visibles = el + sin
    ok = (len(visibles) == 1 and visibles[0].codigo == cod and texto in visibles[0].sugerencia)
    if ok:
        e = visibles[0]
        u = getattr(e, "ubicacion", e)
        ok = (u.linea, u.columna) == (lin, col)
    if not ok:
        fallos += 1
        print("FALLO", cod, repr(src.splitlines()[2] if len(src.splitlines()) > 2 else src))
        for e in visibles:
            u = getattr(e, "ubicacion", e)
            print("     ", e.codigo, f"{u.linea}:{u.columna}", e.sugerencia)

# programa valido: sin errores y tokens identicos a antes
el, sin, der, toks = diag(open(os.path.join(D, "prueba.bf"), encoding="utf-8").read())
if el or sin or der or len(toks) != 91 or any(t.recuperado for t in toks):
    fallos += 1
    print("FALLO prueba.bf", el, sin, len(toks))

# cada error lexico del archivo de ejemplo aparece exactamente una vez, sin errores sintacticos
el, sin, der, _ = diag(open(os.path.join(D, "prueba_errores_lexicos.bf"), encoding="utf-8").read())
codigos = sorted(e.codigo for e in el)
if codigos != [f"EL{i:02d}" for i in range(1, 14)] or sin:
    fallos += 1
    print("FALLO prueba_errores_lexicos.bf", codigos, [(e.codigo, e.ubicacion.linea) for e in sin])

el, sin, der, _ = diag(open(os.path.join(D, "prueba_errores.bf"), encoding="utf-8").read())
if el or len(sin) != 7:
    fallos += 1
    print("FALLO prueba_errores.bf", [(e.codigo, e.ubicacion.linea) for e in sin])

print(f"{len(CASOS) + 3 - fallos}/{len(CASOS) + 3} pruebas OK")
sys.exit(1 if fallos else 0)
