"""
verificar_bd.py — controles de la base de datos en el flujo automático.

  --previa RUTA     antes del commit: la BD debe estar íntegra y no tener menos filas ni
                    menos fechas que la versión anterior (RUTA). Sale con 2 si falla.
  --max-atraso N    después del commit: avisa (sale con 3) si el último boletín tiene más
                    de N días de antigüedad. Corabastos solo publica de lunes a viernes;
                    los puentes festivos suelen dejar huecos de 3 a 6 días.
"""

import argparse
import os
import sqlite3
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo


def resumen(texto: str) -> None:
    print(texto)
    ruta = os.environ.get("GITHUB_STEP_SUMMARY")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(texto + "\n\n")


def estado(db: str):
    con = sqlite3.connect(db)
    try:
        ok = con.execute("PRAGMA integrity_check").fetchone()[0]
        filas, fechas, ultima = con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT fecha), MAX(fecha) FROM precios"
        ).fetchone()
    finally:
        con.close()
    return ok, filas, fechas, ultima


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="data/corabastos.db")
    p.add_argument("--previa")
    p.add_argument("--max-atraso", type=int)
    a = p.parse_args()

    ok, filas, fechas, ultima = estado(a.db)
    if ok != "ok":
        resumen(f"❌ La BD no pasa la verificación de integridad: {ok}")
        return 2

    if a.previa:
        _, filas0, fechas0, ultima0 = estado(a.previa)
        nuevas = filas - filas0
        resumen(f"**Corabastos**: {fechas} boletines, último {ultima}. "
                f"Filas nuevas en esta corrida: {nuevas}.")
        if filas < filas0 or fechas < fechas0:
            resumen(f"❌ La BD nueva tiene menos datos que la anterior "
                    f"({filas} vs {filas0} filas; {fechas} vs {fechas0} fechas). No se guarda.")
            return 2

    if a.max_atraso is not None:
        hoy = datetime.now(ZoneInfo("America/Bogota")).date()
        atraso = (hoy - date.fromisoformat(ultima)).days
        if atraso > a.max_atraso:
            resumen(f"⚠️ Datos atrasados: el último boletín es del {ultima}, hace {atraso} días "
                    f"(umbral: {a.max_atraso}). Revisa si Corabastos cambió la URL o el formato del PDF.")
            return 3
        print(f"Frescura OK: último boletín {ultima} (hace {atraso} días).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
