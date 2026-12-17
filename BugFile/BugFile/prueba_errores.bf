# Programa con errores intencionales para probar la deteccion
CARPETA origen "C:/Descargas";

REGLA multimedia {
    SI extension == "jpg" O {
        MOVER "Imagenes"
    }
}
REGLA documentos {
    RENOMBRAR "Doc_" + ;
    SINO {
        BORRAR;
    }
}
REGLA pesados {
    SI tamano > GB {
        COPIAR "Respaldo";
    }
