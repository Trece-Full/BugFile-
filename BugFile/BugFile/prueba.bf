# Programa de prueba oficial de BugFile
CARPETA origen = "C:/Descargas";





REGLA multimedia {
    SI extension == "jpg" O extension == "png" {
        MOVER "Imagenes";
    }
}
REGLA documentos {
    SI extension == "pdf" O extension == "docx" O extension == "xlsx" {
        RENOMBRAR "Doc_" + nombre;
        MOVER "Documentos";
    }
}
REGLA pesados {
    SI tamano > 1.5 GB {
        MOVER "Archivos_Grandes";
    }
    SINO {
        COPIAR "Respaldo";
    }
}
REGLA depuracsdcsccscsdssdcion {
    SI antiguedad >= 4 {
        BORRAR;
    }
    SINO SI antiguedad >= 30 {
        COMPRIMIR "Archivo_Viejo.zip";
    }
}
