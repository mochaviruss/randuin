"""Tests del cortacircuito hacia el servicio IA (optimizacion de la EFT). No necesitan base: usan un reloj falso y funciones falsas."""
import httpx
import pytest

from app import main
from app.cortacircuito import CircuitoAbierto, CortaCircuito


class Reloj:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def cae():
    raise httpx.ReadTimeout("lento")


def ok():
    return {"score": 0.5}


def nuevo(umbral=3, enfriamiento=10.0):
    reloj = Reloj()
    return CortaCircuito(umbral, enfriamiento, reloj), reloj


def fallar(cb, veces):
    for _ in range(veces):
        with pytest.raises(httpx.ReadTimeout):
            cb.llamar(cae)


def test_cerrado_deja_pasar_las_llamadas():
    cb, _ = nuevo()
    assert cb.llamar(ok) == {"score": 0.5}
    assert cb.estado == "cerrado"


def test_no_abre_antes_del_umbral():
    cb, _ = nuevo(umbral=3)
    fallar(cb, 2)
    assert cb.estado == "cerrado"


def test_abre_al_llegar_al_umbral_y_no_llama_mas():
    cb, _ = nuevo(umbral=3)
    fallar(cb, 3)
    assert cb.estado == "abierto" and cb.aperturas == 1
    llamadas = []
    with pytest.raises(CircuitoAbierto):
        cb.llamar(lambda: llamadas.append(1))
    assert llamadas == [] and cb.rechazadas == 1


def test_un_exito_en_medio_reinicia_la_cuenta():
    cb, _ = nuevo(umbral=3)
    fallar(cb, 2)
    cb.llamar(ok)
    fallar(cb, 2)
    assert cb.estado == "cerrado"


def test_pasado_el_enfriamiento_prueba_una_llamada_y_cierra_si_responde():
    cb, reloj = nuevo(umbral=2, enfriamiento=10)
    fallar(cb, 2)
    reloj.t += 10
    assert cb.estado == "semiabierto"
    assert cb.llamar(ok) == {"score": 0.5}
    assert cb.estado == "cerrado" and cb.resumen()["fallas_seguidas"] == 0


def test_si_la_prueba_falla_vuelve_a_abrir_otro_enfriamiento():
    cb, reloj = nuevo(umbral=2, enfriamiento=10)
    fallar(cb, 2)
    reloj.t += 10
    fallar(cb, 1)                                   # la llamada de prueba
    assert cb.estado == "abierto" and cb.aperturas == 1
    reloj.t += 9
    with pytest.raises(CircuitoAbierto):
        cb.llamar(ok)
    reloj.t += 1
    assert cb.llamar(ok) == {"score": 0.5}


def test_mientras_prueba_solo_pasa_una_llamada():
    cb, reloj = nuevo(umbral=2, enfriamiento=10)
    fallar(cb, 2)
    reloj.t += 10
    resultado = {}

    def prueba():
        with pytest.raises(CircuitoAbierto):        # otra llamada llega mientras la de prueba sigue en vuelo
            cb.llamar(ok)
        resultado["ok"] = True
        return "listo"

    assert cb.llamar(prueba) == "listo" and resultado["ok"]


def test_una_respuesta_rara_no_abre_el_circuito():
    cb, _ = nuevo(umbral=2)
    for _ in range(5):
        with pytest.raises(KeyError):
            cb.llamar(lambda: {}["score"])
    assert cb.estado == "cerrado"


def test_un_5xx_cuenta_como_falla():
    cb, _ = nuevo(umbral=2)

    def cinco_xx():
        r = httpx.Response(503, request=httpx.Request("POST", "http://ia/predict"))
        r.raise_for_status()

    for _ in range(2):
        with pytest.raises(httpx.HTTPStatusError):
            cb.llamar(cinco_xx)
    assert cb.estado == "abierto"


def test_umbral_cero_lo_desactiva():
    cb, _ = nuevo(umbral=0)
    fallar(cb, 20)
    assert cb.estado == "cerrado" and cb.aperturas == 0


def test_circuito_abierto_cae_en_la_misma_reserva_que_un_timeout():
    assert issubclass(CircuitoAbierto, httpx.HTTPError)


def test_pedir_al_modelo_usa_el_circuito(monkeypatch):
    cb, _ = nuevo(umbral=2)
    monkeypatch.setattr(main, "CIRCUITO_IA", cb)
    monkeypatch.setattr(main, "_llamar_al_servicio_ia", lambda v, t: cae())
    for _ in range(2):
        with pytest.raises(httpx.ReadTimeout):
            main.pedir_al_modelo({}, "TX-1")
    with pytest.raises(CircuitoAbierto):
        main.pedir_al_modelo({}, "TX-2")
