"""
Componente lexico (token) que produce el Lexer y consume el Parser.
"""
from dataclasses import dataclass

from TiposTokens import TEXTO


@dataclass
class Token:
    tipo: str
    lexema: str
    linea: int
    columna: int
    ancho: int = 0             # caracteres que ocupa en el codigo (0 = calcularlo)
    recuperado: bool = False   # True si el lexer lo reconstruyo a partir de un error

    @property
    def largo(self):
        if self.ancho:
            return self.ancho
        return len(self.lexema) + (2 if self.tipo == TEXTO else 0)

    def __repr__(self):
        return f"<{self.tipo}, '{self.lexema}', {self.linea}:{self.columna}>"
