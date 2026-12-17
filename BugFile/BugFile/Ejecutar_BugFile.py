"""
Lanzador de BugFile: doble clic en este archivo para abrir la interfaz grafica.

Abre IDE.py con pythonw (sin ventana de consola) y se cierra.
Si no encuentra pythonw, abre la interfaz aqui mismo.
"""
import os
import subprocess
import sys

CARPETA = os.path.dirname(os.path.abspath(__file__))
GUI = os.path.join(CARPETA, "IDE.py")


def buscar_pythonw():
    candidato = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return candidato if os.path.exists(candidato) else None


def main():
    os.chdir(CARPETA)
    pythonw = buscar_pythonw()
    if pythonw:
        subprocess.Popen([pythonw, GUI], cwd=CARPETA,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        return
    # Sin pythonw: se ejecuta la interfaz en este mismo proceso.
    sys.path.insert(0, CARPETA)
    import IDE
    IDE.main()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        input("\nError al abrir BugFile. Pulsa Enter para cerrar...")
