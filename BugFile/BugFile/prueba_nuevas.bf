CARPETA origen = "C:/Descargas";

VISTA_PREVIA;                     

REGLA respaldar_documentos {
    SI extension == "pdf" Y antiguedad >= 30 Y antiguedad <= 90 {
        NORMALIZAR;               
        NOMBRE_MINUSCULAS;
        COPIAR "Respaldo";
    }
}

REGLA ordenar_imagenes {
    SI extension == "jpg" O extension == "png" {
        NORMALIZAR;
        NOMBRE_MINUSCULAS;
        MOVER "Ordenados/" + extension;
    }
}

REGLA documentos_2025 {
    SI fecha_archivo >= "2025-01-01" Y fecha_archivo <= "2025-12-31" {
        COPIAR "Documentos_2025";
    }
}

