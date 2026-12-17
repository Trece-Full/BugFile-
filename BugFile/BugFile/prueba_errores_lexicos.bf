# Programa con un ejemplo de cada error lexico EL01..EL13 (ver errores_lexicos.py)
CARPETA _origen = "C:/Descargas";            # EL06 guion bajo al inicio

REGLA multimedia {
    SI extension == "jpg" @ extension ! "png" {   # EL01 caracter invalido, EL02 '!' solo
        MOVERR "Imagenes";                       # EL03 palabra desconocida
        Mover "Fotos";                           # EL04 mayusculas mezcladas
    }
}
REGLA pesados {
    SI tamaño > 1. GB {                          # EL05 letra no permitida, EL07 real incompleto
        COPIAR "Respaldo";
    }
    SINO SI tamano > 1.5.2 GB O tamano > 10mb {  # EL08 varios puntos, EL09 numero con letras
        COMPRIMIR "Viejos.zip;                   # EL10 texto sin cerrar
    }
}
REGLA comillas {
    MOVER Documentos";                           # EL11 falta la comilla de apertura
    COMPRIMIR Viejos.zip;                        # EL12 texto sin comillas
    COPIAR "Respaldo"";                          # EL13 comilla sobrante
}
