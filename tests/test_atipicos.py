"""
Pruebas de la detección de precios atípicos.
Con pytest:  pytest -q          Sin pytest:  python tests/test_atipicos.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import data  # noqa: E402


def _serie(precios):
    f = pd.bdate_range("2026-01-05", periods=len(precios))
    return pd.DataFrame({"fecha": f, "precio_extra": np.nan, "precio_primera": np.nan,
                         "precio_unidad": np.array(precios, dtype=float)})


# ── casos sintéticos: qué se marca y qué NO ─────────────────────────────────────
def test_marca_un_pico_aislado():
    p = [1000.0] * 40
    p[20] = 22000.0  # canastilla de 22 kg en vez de kilo
    m = data.marcar_atipicos(_serie(p))
    assert m["atipico_unidad"].sum() == 1 and m.loc[20, "atipico_unidad"]


def test_marca_varios_dias_malos_seguidos():
    p = [4500.0] * 40
    p[18:21] = [90000, 90000, 100000]  # como el tomate del 18 al 20 de marzo
    m = data.marcar_atipicos(_serie(p))
    assert m["atipico_unidad"].tolist().count(True) == 3
    assert m.loc[18:20, "atipico_unidad"].all()


def test_marca_cero_de_menos():
    p = [3800.0] * 30
    p[15] = 380.0
    assert data.marcar_atipicos(_serie(p)).loc[15, "atipico_unidad"]


def test_no_marca_una_subida_gradual_aunque_triplique_el_precio():
    p = np.linspace(1000, 3500, 60)  # ×3,5 en 60 boletines: mercado real, no error
    assert not data.marcar_atipicos(_serie(p))["atipico_unidad"].any()


def test_no_marca_un_cambio_de_nivel_sostenido():
    p = [1000.0] * 30 + [6000.0] * 30  # salto ×6 que se mantiene: es el nuevo precio
    assert not data.marcar_atipicos(_serie(p))["atipico_unidad"].any()


def test_no_marca_el_ruido_normal():
    rng = np.random.default_rng(3)
    p = 2000 * np.exp(rng.normal(0, 0.15, 200))  # ±15 % diario, sin errores
    assert not data.marcar_atipicos(_serie(p))["atipico_unidad"].any()


def test_pocos_datos_no_se_juzga():
    assert not data.marcar_atipicos(_serie([1000, 1000, 90000]))["atipico_unidad"].any()


def test_sin_atipicos_recalcula_la_variacion_saltando_el_hueco():
    p = [1000.0] * 20
    p[10] = 50000.0
    p[11] = 1100.0
    limpio = data.sin_atipicos(data.marcar_atipicos(_serie(p)))
    assert pd.isna(limpio.loc[10, "precio_unidad"]) and pd.isna(limpio.loc[10, "variacion_pct"])
    assert abs(limpio.loc[11, "variacion_pct"] - 10.0) < 1e-6  # 1100 contra 1000, no contra 50000
    assert limpio["variacion_pct"].abs().max() < 11


# ── datos reales ────────────────────────────────────────────────────────────────
def test_tomate_chonto_de_marzo_2026():
    d = data.marcar_atipicos(data.serie_completa("TOMATE CHONTO"))
    malas = d[d["atipico_unidad"]]["fecha"].dt.strftime("%Y-%m-%d").tolist()
    # el incidente del 18 al 20 de marzo de 2026 (precio por canastilla ≈ 20-22×) y un 1.500 aislado de 2025
    assert malas == ["2025-04-04", "2026-03-18", "2026-03-19", "2026-03-20"], malas
    limpio = data.sin_atipicos(d)
    assert d["precio_unidad"].max() >= 90000 and limpio["precio_unidad"].max() < 15000
    assert d["variacion_pct"].abs().max() > 1000      # con los errores: saltos de +2000 %
    assert limpio["variacion_pct"].abs().max() < 100  # sin ellos: movimientos de mercado
    t = data.tarjetas(limpio)
    assert t["max_anio"] < 15000 and t["ultimo_precio"] > 0


def test_series_limpias_siguen_limpias():
    assert not data.serie_completa("PAPA PASTUSA")["atipico"].any()


def test_cebolla_error_en_calidad_primera_no_en_precio_unidad():
    # 21 y 25-mar-2025: calidad primera en $700.000 (lo normal ≈ $50.000); el precio unidad es normal
    d = data.serie_completa("CEBOLLA CABEZONA BLANCA")
    assert not d["atipico_unidad"].any()
    malas = d[d["atipico_primera"]]["fecha"].dt.strftime("%Y-%m-%d").tolist()
    assert malas == ["2025-03-21", "2025-03-25"], malas
    assert not d["atipico_extra"].any()


def test_zanahoria_cero_de_mas_y_de_menos():
    d = data.serie_completa("ZANAHORIA")
    malas = set(d[d["atipico_unidad"]]["fecha"].dt.strftime("%Y-%m-%d"))
    assert {"2026-05-11", "2026-05-15"} <= malas


def test_catalogo_excluye_atipicos_pero_conserva_columnas():
    limpio = data.catalogo_estadisticas(True).set_index("nombre")
    crudo = data.catalogo_estadisticas(False).set_index("nombre")
    assert list(limpio.columns) == ["grupo", "categoria", "registros", "desde", "hasta",
                                    "ultimo_precio", "precio_promedio", "precio_min", "precio_max"]
    assert crudo.loc["TOMATE CHONTO", "precio_max"] >= 90000
    assert limpio.loc["TOMATE CHONTO", "precio_max"] < 15000
    assert len(limpio) == len(crudo) == len(data.lista_productos())
    assert (limpio["registros"] == crudo["registros"]).all()  # no se pierden registros, solo se ignoran en las cifras


if __name__ == "__main__":
    pruebas = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    fallos = 0
    for nombre, f in pruebas:
        try:
            f(); print(f"  ok    {nombre}")
        except Exception as e:  # noqa: BLE001
            fallos += 1; print(f"  FALLA {nombre}: {type(e).__name__}: {e}")
    print(f"\n{len(pruebas) - fallos}/{len(pruebas)} pruebas pasan")
    sys.exit(1 if fallos else 0)
