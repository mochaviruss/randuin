"""Cortacircuito (circuit breaker) para las llamadas del dominio al servicio de IA.

Problema medido en la EP3: con el endpoint de SageMaker frio (cold start de 6 a 11 s) o saturado, cada decision esperaba los 100 ms del
timeout antes de caer en la politica de reserva. Con trafico alto, eso sube la latencia de todo el dominio (p99 de 519 ms a 78 req/s) y
carga de conexiones colgadas al servicio IA justo cuando mas dificil le es responder.

Que hace: tras `umbral_fallas` fallas seguidas abre el circuito y, mientras dura el `enfriamiento_s`, NO llama al servicio IA: levanta
CircuitoAbierto de inmediato (microsegundos) y el dominio decide por la reserva. Pasado el enfriamiento deja pasar UNA llamada de prueba
(semiabierto): si responde bien, cierra; si falla, vuelve a abrir. Las decisiones no cambian de criterio (la reserva es la misma), solo
dejan de pagar el timeout. umbral_fallas = 0 lo desactiva.
"""
import threading
import time

import httpx


class CircuitoAbierto(httpx.HTTPError):
    """El circuito esta abierto: no se llamo al servicio IA. Hereda de HTTPError para caer en la misma reserva que un timeout."""


class CortaCircuito:
    def __init__(self, umbral_fallas: int = 5, enfriamiento_s: float = 10.0, reloj=time.monotonic):
        self.umbral_fallas = umbral_fallas
        self.enfriamiento_s = enfriamiento_s
        self._reloj = reloj
        self._cerrojo = threading.Lock()
        self._fallas = 0                  # fallas seguidas
        self._abierto_desde: float | None = None
        self._probando = False            # hay una llamada de prueba en vuelo (semiabierto)
        self.aperturas = 0                # veces que se abrio desde que arranco
        self.rechazadas = 0               # llamadas que no se hicieron por estar abierto

    @property
    def estado(self) -> str:
        with self._cerrojo:
            return self._estado()

    def _estado(self) -> str:
        if self._abierto_desde is None:
            return "cerrado"
        if self._probando or self._reloj() - self._abierto_desde >= self.enfriamiento_s:
            return "semiabierto"
        return "abierto"

    def llamar(self, funcion, *args, **kwargs):
        """Ejecuta `funcion`; si el circuito esta abierto levanta CircuitoAbierto sin ejecutarla."""
        if self.umbral_fallas <= 0:
            return funcion(*args, **kwargs)
        with self._cerrojo:
            if self._abierto_desde is not None:
                if self._probando or self._reloj() - self._abierto_desde < self.enfriamiento_s:
                    self.rechazadas += 1
                    raise CircuitoAbierto("circuito abierto: el servicio IA no responde, se usa la reserva")
                self._probando = True     # esta llamada es la de prueba
        try:
            resultado = funcion(*args, **kwargs)
        except httpx.HTTPError:           # timeout, caido o 5xx: cuenta como falla
            self._registrar_falla()
            raise
        except Exception:                 # respuesta rara (KeyError, ValueError): el servicio respondio, no abre el circuito
            self._registrar_exito()
            raise
        self._registrar_exito()
        return resultado

    def _registrar_falla(self) -> None:
        with self._cerrojo:
            self._fallas += 1
            era_prueba = self._probando
            self._probando = False
            if era_prueba or (self._abierto_desde is None and self._fallas >= self.umbral_fallas):
                if self._abierto_desde is None:
                    self.aperturas += 1
                self._abierto_desde = self._reloj()

    def _registrar_exito(self) -> None:
        with self._cerrojo:
            self._fallas = 0
            self._probando = False
            self._abierto_desde = None

    def resumen(self) -> dict:
        with self._cerrojo:
            return {"estado": self._estado(), "fallas_seguidas": self._fallas, "umbral_fallas": self.umbral_fallas,
                    "enfriamiento_s": self.enfriamiento_s, "aperturas": self.aperturas, "llamadas_evitadas": self.rechazadas}
