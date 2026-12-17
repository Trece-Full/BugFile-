"""
Tabla de simbolos de BugFile.

El Parser la llena mientras analiza el programa. Registra cada nombre que
aparece en el codigo con su categoria, la linea donde aparece por primera vez,
cuantas veces se usa y un valor asociado:

    Categoria              Ejemplo en el codigo                      Valor
    ---------------------  ----------------------------------------  -----------------------
    Carpeta de origen      CARPETA origen = "C:/Descargas";          C:/Descargas
    Regla                  REGLA multimedia { ... }                  acciones que contiene
    Criterio de filtrado   SI extension == "jpg"                     == "jpg" · == "png"
    Carpeta destino        MOVER "Imagenes";  COPIAR "Respaldo";     MOVER / COPIAR
    Archivo comprimido     COMPRIMIR "Viejos.zip";                   COMPRIMIR
    Nombre nuevo           RENOMBRAR "Doc_" + nombre;                RENOMBRAR
    Identificador          MOVER destino;   (nombre sin declarar)    no declarado
    Carpeta excluida       EXCLUIR_CARPETA "Importante";            EXCLUIR_CARPETA
"""
from enum import Enum


class TipoSimbolo(Enum):
    CARPETA_ORIGEN = "Carpeta de origen"
    REGLA = "Regla"
    CRITERIO = "Criterio de filtrado"
    CARPETA_DESTINO = "Carpeta destino"
    ARCHIVO_COMPRIMIDO = "Archivo comprimido"
    NOMBRE_NUEVO = "Nombre nuevo"
    CARPETA_EXCLUIDA = "Carpeta excluida"
    IDENTIFICADOR = "Identificador"


class SymbolInfo:
    def __init__(self, nombre: str, tipo: TipoSimbolo, linea: int, valor: str = ""):
        self.nombre = nombre
        self.tipo = tipo
        self.linea = linea            # primera aparicion
        self.lineas = [linea]         # todas las apariciones
        self.usos = 1
        self.valores = [valor] if valor else []

    @property
    def valor(self) -> str:
        return " · ".join(self.valores)

    def agregar_valor(self, valor: str) -> None:
        if valor and valor not in self.valores:
            self.valores.append(valor)

    def __str__(self) -> str:
        extra = f"  valor='{self.valor}'" if self.valor else ""
        return (f"[{self.tipo.value}]  '{self.nombre}'  "
                f"(línea {self.linea}, usos: {self.usos}){extra}")


class TablaSimbolos:
    """Tabla de simbolos del compilador BugFile.

    La clave es (nombre, categoria): un mismo texto puede ser, por ejemplo,
    nombre de una regla y carpeta destino a la vez sin mezclarse.
    """

    def __init__(self):
        self._tabla: dict[tuple, SymbolInfo] = {}

    def registrar(self, nombre: str, tipo: TipoSimbolo, linea: int, valor: str = "") -> SymbolInfo:
        """Agrega el simbolo o, si ya existe, suma un uso y guarda el valor nuevo."""
        clave = (nombre, tipo)
        info = self._tabla.get(clave)
        if info is None:
            info = self._tabla[clave] = SymbolInfo(nombre, tipo, linea, valor)
        else:
            info.usos += 1
            info.lineas.append(linea)
            info.agregar_valor(valor)
        return info

    def buscar(self, nombre: str, tipo: TipoSimbolo = None) -> SymbolInfo | None:
        if tipo is not None:
            return self._tabla.get((nombre, tipo))
        for (n, _), info in self._tabla.items():
            if n == nombre:
                return info
        return None

    def existe(self, nombre: str, tipo: TipoSimbolo = None) -> bool:
        return self.buscar(nombre, tipo) is not None

    def todos(self) -> list[SymbolInfo]:
        return sorted(self._tabla.values(), key=lambda s: (s.linea, list(TipoSimbolo).index(s.tipo)))

    def por_tipo(self, tipo: TipoSimbolo) -> list[SymbolInfo]:
        return [s for s in self.todos() if s.tipo == tipo]

    def __len__(self):
        return len(self._tabla)

    def mostrar(self) -> None:
        simbolos = self.todos()
        if not simbolos:
            print("  (tabla vacía)")
            return
        ancho_n = max(len(s.nombre) for s in simbolos) + 2
        ancho_t = max(len(s.tipo.value) for s in simbolos) + 2
        header = (f"  {'Nombre':<{ancho_n}} {'Categoría':<{ancho_t}} "
                  f"{'Línea':>6}  {'Usos':>5}  Valor")
        print(header)
        print("  " + "─" * (len(header) - 2))
        for s in simbolos:
            print(f"  {s.nombre:<{ancho_n}} {s.tipo.value:<{ancho_t}} "
                  f"{s.linea:>6}  {s.usos:>5}  {s.valor}")
