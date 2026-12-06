"""Genera los modelos BPMN de la EFT (Anexo F): el proceso de decision de fraude de Kipu Pagos, AS-IS (hoy, con el motor de reglas legado) y TO-BE
(con Randuin). Sale un .drawio editable con dos paginas y su exportacion a SVG y PNG.

    python docs/bpmn/generar_bpmn.py   ->  docs/bpmn/bpmn-as-is-to-be.drawio  y  docs/bpmn/png/*.png, *.svg

Se abre en draw.io (app.diagrams.net). Todo sale de las definiciones de este archivo: el .drawio y las imagenes no pueden contar historias distintas.
Solo hace falta Python y PyMuPDF para los PNG (pip install pymupdf).
"""
from __future__ import annotations

import html
import math
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FECHA, VERSION = "02-12-2026", "1.0"
FONT = 'font-family="Helvetica, Arial, sans-serif"'
INK, ROJO, VERDE, NARANJA, AZUL = "#2B3445", "#C62828", "#2E7D32", "#D9822B", "#1168BD"


def partir_lineas(t, n):
    return chr(10).join(partir(t, n * 5.9, 10.5))


def esc(s):
    return html.escape(s, quote=True)


def partir(texto, ancho, tam=11):
    ch = tam * 0.54
    maximo = max(4, int(ancho / ch))
    lineas, actual = [], ""
    for p in texto.split():
        prueba = f"{actual} {p}".strip()
        if len(prueba) <= maximo or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = p
    if actual:
        lineas.append(actual)
    return lineas or [""]


def negrita_attr(negrita):
    return ' font-weight="bold"' if negrita else ""


class Lienzo:
    def __init__(self, nombre, titulo, ancho, alto):
        self.nombre, self.titulo, self.ancho, self.alto = nombre, titulo, ancho, alto
        self.svg, self.dio, self.n = [], [], 0

    def _id(self, p="c"):
        self.n += 1
        return f"{p}{self.n}"

    # ----------------------------------------------------------------------------------------------------- texto suelto
    def texto(self, x, y, t, tam=11, ancla="start", color=INK, negrita=False, ancho=None, fondo=False):
        lineas = partir(t, ancho, tam) if ancho else t.split("\n")
        il = tam + 3
        w = max(len(l) for l in lineas) * tam * 0.54 + 6
        if fondo:
            x0 = x - w / 2 if ancla == "middle" else x - 3
            self.svg.append(f'<rect x="{x0:.1f}" y="{y - tam:.1f}" width="{w:.1f}" height="{il * len(lineas) + 1:.1f}" fill="#FFFFFF" fill-opacity="0.92"/>')
        for i, l in enumerate(lineas):
            self.svg.append(f'<text x="{x}" y="{y + i * il:.1f}" font-size="{tam}" text-anchor="{ancla}" fill="{color}" {FONT}{negrita_attr(negrita)}>{esc(l)}</text>')
        al = {"start": "left", "middle": "center", "end": "right"}[ancla]
        ancho_c = max(60, w + 20)
        x0 = x if ancla == "start" else x - ancho_c / 2
        self.dio.append(f'<mxCell id="{self._id("t")}" value="{esc("<br>".join(esc(l) for l in lineas))}" style="text;html=1;fontSize={tam};align={al};'
                        f'verticalAlign=top;fontColor={color};{"fontStyle=1;" if negrita else ""}labelBackgroundColor={"#FFFFFF" if fondo else "none"};" vertex="1" parent="1">'
                        f'<mxGeometry x="{x0:.0f}" y="{y - tam - 2:.0f}" width="{ancho_c:.0f}" height="{il * len(lineas) + 4}" as="geometry"/></mxCell>')

    # ---------------------------------------------------------------------------------------------------- pools y carriles
    def pool(self, x, y, w, h, nombre, color="#EEF2F7"):
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" stroke="{INK}" stroke-width="1.6"/>')
        self.svg.append(f'<line x1="{x + 30}" y1="{y}" x2="{x + 30}" y2="{y + h}" stroke="{INK}" stroke-width="1.6"/>')
        self._rot(x + 15, y + h / 2, nombre, h - 10, 12.5, True)
        self.dio.append(f'<mxCell id="{self._id("p")}" value="{esc(nombre)}" style="swimlane;horizontal=0;startSize=30;html=1;fillColor={color};strokeColor={INK};'
                        f'fontStyle=1;fontSize=12;swimlaneFillColor={color};" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    def carril(self, x, y, w, h, nombre):
        """Un carril dentro de un pool: x es el borde izquierdo del pool."""
        self.svg.append(f'<rect x="{x + 30}" y="{y}" width="{w - 30}" height="{h}" fill="#FFFFFF" stroke="{INK}" stroke-width="1.2"/>')
        self.svg.append(f'<line x1="{x + 60}" y1="{y}" x2="{x + 60}" y2="{y + h}" stroke="{INK}" stroke-width="1.2"/>')
        self._rot(x + 45, y + h / 2, nombre, h - 8, 11, True)
        self.dio.append(f'<mxCell id="{self._id("l")}" value="{esc(nombre)}" style="swimlane;horizontal=0;startSize=30;html=1;fillColor=#FFFFFF;strokeColor={INK};'
                        f'fontSize=11;swimlaneFillColor=#FFFFFF;" vertex="1" parent="1"><mxGeometry x="{x + 30}" y="{y}" width="{w - 30}" height="{h}" as="geometry"/></mxCell>')

    def _rot(self, cx, cy, t, ancho, tam, negrita=False):
        lineas = partir(t, ancho, tam)
        il = tam + 2
        for i, l in enumerate(lineas):
            self.svg.append(f'<text transform="translate({cx + (i - (len(lineas) - 1) / 2) * il:.1f},{cy:.1f}) rotate(-90)" text-anchor="middle" dominant-baseline="middle" '
                            f'font-size="{tam}" fill="{INK}" {FONT}{negrita_attr(negrita)}>{esc(l)}</text>')

    # ---------------------------------------------------------------------------------------------------------- tareas
    def tarea(self, x, y, w, h, t, tipo="normal", marca=None):
        fondo, borde, dash = {"normal": ("#FFFFFF", INK, ""), "ia": ("#DCEBFA", AZUL, ""), "llm": ("#E8F0FE", AZUL, ""),
                              "falla": ("#FFF1E0", NARANJA, ' stroke-dasharray="6 3"'), "humano": ("#E9F5EA", VERDE, ""),
                              "dolor": ("#FDECEC", ROJO, "")}[tipo]
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fondo}" stroke="{borde}" stroke-width="1.8"{dash}/>')
        lineas = partir(t, w - 14, 11)
        y0 = y + h / 2 - (len(lineas) - 1) * 7 + 4
        for i, l in enumerate(lineas):
            self.svg.append(f'<text x="{x + w / 2}" y="{y0 + i * 14:.1f}" text-anchor="middle" font-size="11" fill="#111" {FONT}>{esc(l)}</text>')
        self.dio.append(f'<mxCell id="{self._id("k")}" value="{esc(t)}" style="rounded=1;arcSize=12;whiteSpace=wrap;html=1;fontSize=11;fillColor={fondo};strokeColor={borde};'
                        f'strokeWidth=1.8;{"dashed=1;" if dash else ""}" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        if marca:
            self.insignia(x + 8, y - 4, marca, AZUL if marca in ("IA", "LLM") else VERDE)

    def insignia(self, x, y, t, color):
        w = 14 + len(t) * 6.5
        self.svg.append(f'<rect x="{x}" y="{y - 9}" width="{w}" height="18" rx="9" fill="{color}"/>')
        self.svg.append(f'<text x="{x + w / 2}" y="{y + 4}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#fff" {FONT}>{esc(t)}</text>')
        self.dio.append(f'<mxCell id="{self._id("b")}" value="{esc(t)}" style="rounded=1;arcSize=50;html=1;fontSize=10;fontStyle=1;fontColor=#FFFFFF;fillColor={color};strokeColor=none;" '
                        f'vertex="1" parent="1"><mxGeometry x="{x}" y="{y - 9}" width="{w}" height="18" as="geometry"/></mxCell>')

    def dolor(self, x, y, n, tono="rojo"):
        c = ROJO if tono == "rojo" else VERDE
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{c}"/><text x="{x}" y="{y + 4.5}" text-anchor="middle" font-size="12.5" font-weight="bold" fill="#fff" {FONT}>{n}</text>')
        self.dio.append(f'<mxCell id="{self._id("d")}" value="{n}" style="ellipse;html=1;fontSize=12;fontStyle=1;fontColor=#FFFFFF;fillColor={c};strokeColor=none;" vertex="1" parent="1">'
                        f'<mxGeometry x="{x - 11}" y="{y - 11}" width="22" height="22" as="geometry"/></mxCell>')

    # ------------------------------------------------------------------------------------------------------- compuertas
    def compuerta(self, cx, cy, tipo="x", r=22):
        self.svg.append(f'<polygon points="{cx},{cy - r} {cx + r},{cy} {cx},{cy + r} {cx - r},{cy}" fill="#FFFFFF" stroke="{INK}" stroke-width="1.8"/>')
        if tipo == "x":
            self.svg.append(f'<path d="M {cx - 8},{cy - 8} L {cx + 8},{cy + 8} M {cx + 8},{cy - 8} L {cx - 8},{cy + 8}" stroke="{INK}" stroke-width="2.4"/>')
            sim = "exclusiveGw"
        else:
            self.svg.append(f'<circle cx="{cx}" cy="{cy}" r="9" fill="none" stroke="{INK}" stroke-width="2.4"/>')
            sim = "inclusiveGw"
        self.dio.append(f'<mxCell id="{self._id("g")}" value="" style="shape=mxgraph.bpmn.shape;perimeter=rhombusPerimeter;background=gateway;outline=none;symbol={sim};html=1;'
                        f'strokeColor={INK};fillColor=#FFFFFF;" vertex="1" parent="1"><mxGeometry x="{cx - r}" y="{cy - r}" width="{2 * r}" height="{2 * r}" as="geometry"/></mxCell>')

    # -------------------------------------------------------------------------------------------------------- eventos
    def evento(self, cx, cy, tipo, r=15):
        if tipo == "inicio":
            self.svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#FFFFFF" stroke="{INK}" stroke-width="1.8"/>')
            est = "outline=standard;symbol=general;"
        elif tipo == "fin":
            self.svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#FFFFFF" stroke="{INK}" stroke-width="4.5"/>')
            est = "outline=end;symbol=terminate;"
        elif tipo == "recibe":
            self.svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#FFFFFF" stroke="{INK}" stroke-width="1.8"/><circle cx="{cx}" cy="{cy}" r="{r - 3.5}" fill="none" stroke="{INK}" stroke-width="1.2"/>'
                            f'<rect x="{cx - 6}" y="{cy - 4}" width="12" height="8" fill="none" stroke="{INK}" stroke-width="1.1"/><path d="M {cx - 6},{cy - 4} L {cx},{cy + 1} L {cx + 6},{cy - 4}" fill="none" stroke="{INK}" stroke-width="1.1"/>')
            est = "outline=catching;symbol=message;"
        else:   # temporizador de borde
            self.svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r - 1}" fill="#FFFFFF" stroke="{NARANJA}" stroke-width="1.8"/><circle cx="{cx}" cy="{cy}" r="{r - 4.5}" fill="none" stroke="{NARANJA}" stroke-width="1.2"/>'
                            f'<path d="M {cx},{cy - 5} L {cx},{cy} L {cx + 4},{cy + 2}" fill="none" stroke="{NARANJA}" stroke-width="1.3"/>')
            est = "outline=boundNonint;symbol=timer;"
        self.dio.append(f'<mxCell id="{self._id("e")}" value="" style="shape=mxgraph.bpmn.shape;perimeter=ellipsePerimeter;{est}html=1;strokeColor={INK};fillColor=#FFFFFF;" vertex="1" parent="1">'
                        f'<mxGeometry x="{cx - r}" y="{cy - r}" width="{2 * r}" height="{2 * r}" as="geometry"/></mxCell>')

    # -------------------------------------------------------------------------------------------------------- flechas
    def flujo(self, pts, texto="", lp=None, tipo="sec", ancho_tx=None):
        color = {"sec": INK, "falla": NARANJA, "msg": INK, "asoc": VERDE}[tipo]
        dash = {"sec": "", "falla": ' stroke-dasharray="7 3"', "msg": ' stroke-dasharray="6 4"', "asoc": ' stroke-dasharray="2 4"'}[tipo]
        d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        s = f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{dash}/>'
        (x0, y0), (x1, y1) = pts[-2], pts[-1]
        dx, dy = x1 - x0, y1 - y0
        n = math.hypot(dx, dy) or 1
        dx, dy = dx / n, dy / n
        px, py = -dy, dx
        bx, by = x1 - dx * 11, y1 - dy * 11
        if tipo == "msg":
            s += (f'<polygon points="{x1:.1f},{y1:.1f} {bx + px * 5:.1f},{by + py * 5:.1f} {bx - px * 5:.1f},{by - py * 5:.1f}" fill="#FFFFFF" stroke="{color}" stroke-width="1.4"/>'
                  f'<circle cx="{pts[0][0]}" cy="{pts[0][1]}" r="3.5" fill="#FFFFFF" stroke="{color}" stroke-width="1.4"/>')
        else:
            s += f'<polygon points="{x1:.1f},{y1:.1f} {bx + px * 5:.1f},{by + py * 5:.1f} {bx - px * 5:.1f},{by - py * 5:.1f}" fill="{color}" stroke="{color}"/>'
        self.svg.append(s)
        pp = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts[1:-1])
        est = {"sec": "endArrow=block;endFill=1;", "falla": "endArrow=block;endFill=1;dashed=1;", "msg": "endArrow=block;endFill=0;startArrow=oval;startFill=0;dashed=1;",
               "asoc": "endArrow=open;endFill=0;dashed=1;dashPattern=2 4;"}[tipo]
        self.dio.append(f'<mxCell id="{self._id("f")}" value="" style="html=1;rounded=0;strokeColor={color};strokeWidth=1.6;{est}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                        f'<mxPoint x="{pts[0][0]}" y="{pts[0][1]}" as="sourcePoint"/><mxPoint x="{pts[-1][0]}" y="{pts[-1][1]}" as="targetPoint"/><Array as="points">{pp}</Array></mxGeometry></mxCell>')
        if texto:
            self.texto(lp[0], lp[1], texto, 10.5, "middle", color if tipo != "msg" else INK, ancho=ancho_tx, fondo=True)

    def etiqueta(self, cx, y, t, ancho=110, tam=10.5):
        self.texto(cx, y, t, tam, "middle", INK, ancho=ancho)

    # ------------------------------------------------------------------------------------------------------- leyenda
    def leyenda(self, x, y, items):
        self.texto(x, y, "Leyenda", 12.5, negrita=True)
        for i, (tipo, t) in enumerate(items):
            yy = y + 18 + i * 21
            flecha = f'<polygon points="{x + 34},{yy} {x + 24},{yy - 5} {x + 24},{yy + 5}"'
            if tipo == "sec":
                self.svg.append(f'<path d="M {x} {yy} L {x + 34} {yy}" stroke="{INK}" stroke-width="1.6"/>{flecha} fill="{INK}"/>')
            elif tipo == "falla":
                self.svg.append(f'<path d="M {x} {yy} L {x + 34} {yy}" stroke="{NARANJA}" stroke-width="1.6" stroke-dasharray="7 3"/>{flecha} fill="{NARANJA}"/>')
            elif tipo == "msg":
                self.svg.append(f'<path d="M {x} {yy} L {x + 34} {yy}" stroke="{INK}" stroke-width="1.6" stroke-dasharray="6 4"/>{flecha} fill="#fff" stroke="{INK}"/>')
            elif tipo == "asoc":
                self.svg.append(f'<path d="M {x} {yy} L {x + 34} {yy}" stroke="{VERDE}" stroke-width="1.6" stroke-dasharray="2 4"/>')
            elif tipo in ("dolor", "resp"):
                self.svg.append(f'<circle cx="{x + 17}" cy="{yy}" r="9" fill="{ROJO if tipo == "dolor" else VERDE}"/>')
            elif tipo == "evento-t":
                self.svg.append(f'<circle cx="{x + 17}" cy="{yy}" r="8" fill="#fff" stroke="{NARANJA}" stroke-width="1.6"/><path d="M {x + 17},{yy - 4} L {x + 17},{yy} L {x + 20},{yy + 2}" fill="none" stroke="{NARANJA}" stroke-width="1.2"/>')
            elif tipo in ("ia", "c"):
                col = AZUL if tipo == "ia" else VERDE
                self.svg.append(f'<rect x="{x + 3}" y="{yy - 8}" width="28" height="16" rx="8" fill="{col}"/><text x="{x + 17}" y="{yy + 4}" text-anchor="middle" font-size="10" font-weight="bold" fill="#fff" {FONT}>{"IA" if tipo == "ia" else "C"}</text>')
            else:
                fondo, borde, dash = {"t-ia": ("#DCEBFA", AZUL, ""), "t-falla": ("#FFF1E0", NARANJA, ' stroke-dasharray="6 3"'), "t-humano": ("#E9F5EA", VERDE, ""),
                                      "t-dolor": ("#FDECEC", ROJO, ""), "t": ("#FFFFFF", INK, "")}[tipo]
                self.svg.append(f'<rect x="{x}" y="{yy - 8}" width="34" height="16" rx="4" fill="{fondo}" stroke="{borde}" stroke-width="1.6"{dash}/>')
            self.svg.append(f'<text x="{x + 46}" y="{yy + 4}" font-size="11" fill="{INK}" {FONT}>{esc(t)}</text>')
            self.dio.append(f'<mxCell id="{self._id("y")}" value="{esc(t)}" style="text;html=1;fontSize=11;align=left;" vertex="1" parent="1"><mxGeometry x="{x + 46}" y="{yy - 9}" width="520" height="18" as="geometry"/></mxCell>')

    # ------------------------------------------------------------------------------------------------------- salida
    def a_svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.ancho}" height="{self.alto}" viewBox="0 0 {self.ancho} {self.alto}">'
                f'<rect width="{self.ancho}" height="{self.alto}" fill="#FFFFFF"/>'
                f'<text x="24" y="30" font-size="16" font-weight="bold" fill="#1C2430" {FONT}>{esc(self.titulo)}</text>' + "\n".join(self.svg) + "</svg>")

    def a_drawio(self, i):
        cuerpo = "\n        ".join(['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>'] + self.dio)
        return (f'  <diagram name="{esc(self.nombre)}" id="bpmn-{i}">\n    <mxGraphModel dx="{self.ancho}" dy="{self.alto}" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" '
                f'fold="1" page="0" pageScale="1" pageWidth="{self.ancho}" pageHeight="{self.alto}" math="0" shadow="0">\n      <root>\n        {cuerpo}\n      </root>\n    </mxGraphModel>\n  </diagram>')


# ======================================================================================================================
#                                                        AS-IS
# ======================================================================================================================
def as_is():
    L = Lienzo("AS-IS (hoy)", f"BPMN AS-IS · Decisión de cada pago en Kipu Pagos con el motor de reglas legado · {FECHA} · Versión {VERSION}", 1720, 860)
    X, Wp = 20, 1060
    L.pool(X, 60, Wp, 110, "Cliente")
    L.pool(X, 190, Wp, 470, "Kipu Pagos")
    L.carril(X, 190, Wp, 150, "Core de Pagos")
    L.carril(X, 340, Wp, 140, "Motor de reglas legado (Java)")
    L.carril(X, 480, Wp, 180, "Analista de fraude")
    # Cliente
    L.evento(105, 105, "inicio"); L.tarea(150, 75, 120, 60, "Pagar con tarjeta"); L.flujo([(120, 105), (150, 105)])
    for cx, tx in [(700, "Compra aprobada"), (920, "Compra rechazada"), (1040, "Pago liberado, horas después")]:
        L.evento(cx, 105, "recibe"); L.texto(cx - 22, 102, partir_lineas(tx, 12), 10.5, "end")
    # Core
    L.tarea(110, 215, 120, 60, "Recibir el pedido de pago")
    L.tarea(270, 215, 120, 60, "Pedir la decisión al motor legado")
    L.tarea(520, 215, 120, 60, "Autorizar el pago")
    L.evento(700, 245, "fin")
    L.tarea(760, 215, 120, 60, "Rechazar el pago")
    L.evento(920, 245, "fin")
    # Motor
    L.tarea(270, 380, 120, 60, "Evaluar con reglas fijas (Java)", "dolor")
    L.compuerta(452, 410, "x"); L.etiqueta(452, 456, "¿Alguna regla marcó?", 100)
    L.tarea(520, 380, 120, 60, "Bloquear la transacción", "dolor")
    # Analista
    L.tarea(520, 520, 120, 60, "Revisar el caso a mano, sin razones ni prioridad", "dolor")
    L.compuerta(722, 550, "x"); L.etiqueta(676, 600, "¿Es fraude?", 80)
    L.tarea(800, 490, 120, 50, "Confirmar el bloqueo")
    L.tarea(800, 580, 120, 50, "Liberar el pago y llamar al cliente", "dolor")
    L.evento(980, 515, "fin"); L.etiqueta(1010, 548, "Bloqueo confirmado", 80)
    L.evento(980, 605, "fin")
    # flujos
    L.flujo([(190, 135), (190, 215)], "Pedido de pago", (190, 180), "msg", 60)
    L.flujo([(230, 245), (270, 245)])
    L.flujo([(330, 275), (330, 380)])
    L.flujo([(390, 410), (430, 410)])
    L.flujo([(452, 388), (452, 245), (520, 245)], "No", (452, 330))
    L.flujo([(640, 245), (684, 245)])
    L.flujo([(700, 229), (700, 122)], "", None, "msg")
    L.flujo([(474, 410), (520, 410)], "Sí", (497, 400))
    L.flujo([(640, 410), (820, 410), (820, 275)])
    L.flujo([(880, 245), (904, 245)])
    L.flujo([(920, 229), (920, 122)], "", None, "msg")
    L.flujo([(580, 440), (580, 520)])
    L.flujo([(640, 550), (700, 550)])
    L.flujo([(722, 528), (722, 515), (800, 515)], "Sí", (760, 505))
    L.flujo([(722, 572), (722, 605), (800, 605)], "No", (760, 618))
    L.flujo([(920, 515), (964, 515)])
    L.flujo([(920, 605), (964, 605)])
    L.flujo([(996, 605), (1040, 605), (1040, 122)], "", None, "msg")
    # dolores
    for (x, y, n) in [(388, 382, 1), (638, 382, 2), (638, 522, 3), (918, 582, 4), (272, 382, 5), (878, 492, 6)]:
        L.dolor(x, y, n)
    # panel de dolores
    px = 1110
    L.svg.append(f'<rect x="{px}" y="60" width="590" height="600" fill="#FFF8F8" stroke="{ROJO}" stroke-width="1.4"/>')
    L.texto(px + 14, 84, "Puntos de dolor del proceso de hoy", 13.5, negrita=True, color=ROJO)
    dolores = [
        (1, "Reglas fijas: 40 % de los bloqueos son falsos positivos y el motor tarda p99 210 ms (la meta es p99 < 100 ms)."),
        (2, "Bloquea sin dar razón: 460 clientes legítimos bloqueados cada día, sobre 200.000 transacciones diarias."),
        (3, "La cola de revisión no tiene prioridad ni razones: 6 analistas, de 08:00 a 22:00, abren caso por caso."),
        (4, "El cliente bueno espera horas y reclama. Los falsos positivos cuestan USD 1,16 M al año, más del doble que el fraude (USD 0,5 M)."),
        (5, "Reglas y umbrales viven dentro del código Java: cambiarlos exige desplegar, y nadie puede reconstruir por qué se decidió algo."),
        (6, "Lo que el analista resuelve no vuelve al motor: el sistema no aprende de sus propios errores."),
    ]
    y = 118
    for n, t in dolores:
        L.dolor(px + 24, y - 4, n)
        ls = partir(t, 500, 11.5)
        L.texto(px + 46, y, "\n".join(ls), 11.5)
        y += 14.5 * len(ls) + 28
    L.texto(px + 14, 640, "Las cifras son las del enunciado del caso; los pasos son los del motor legado y la cola de analistas.", 10, ancho=560, color="#5A6678")
    L.leyenda(24, 700, [("t", "Tarea"), ("t-dolor", "Tarea con un punto de dolor"), ("sec", "Flujo de secuencia"), ("msg", "Flujo de mensaje (entre pools)"), ("dolor", "Punto de dolor numerado")])
    return L


# ======================================================================================================================
#                                                        TO-BE
# ======================================================================================================================
def to_be():
    L = Lienzo("TO-BE (con Randuin)", f"BPMN TO-BE · Decisión de cada pago en Kipu Pagos con Randuin · {FECHA} · Versión {VERSION}", 1900, 1500)
    X, Wp = 20, 1860
    L.pool(X, 60, Wp, 110, "Cliente")
    L.pool(X, 190, Wp, 840, "Kipu Pagos")
    L.carril(X, 190, Wp, 220, "Core de Pagos")
    L.carril(X, 410, Wp, 220, "Randuin · reglas y decisión")
    L.carril(X, 630, Wp, 110, "Modelo de IA (SageMaker)")
    L.carril(X, 740, Wp, 180, "Analista de fraude")
    L.carril(X, 920, Wp, 110, "Gerencia de Riesgo")
    L.pool(X, 1050, Wp, 110, "LLM (API de NVIDIA)")
    # Cliente
    L.evento(105, 105, "inicio"); L.tarea(150, 75, 120, 60, "Pagar con tarjeta"); L.flujo([(120, 105), (150, 105)])
    for cx, tx in [(1500, "Pago en revisión"), (1600, "Compra aprobada"), (1700, "Compra rechazada")]:
        L.evento(cx, 105, "recibe"); L.texto(cx - 22, 102, partir_lineas(tx, 12), 10.5, "end")
    # Core
    L.tarea(110, 210, 120, 60, "Recibir el pedido de pago")
    L.tarea(270, 210, 120, 60, "Pedir la decisión a Randuin")
    L.evento(390, 240, "timer"); L.texto(408, 222, "150 ms sin respuesta", 10, color=NARANJA)
    L.tarea(440, 270, 120, 60, "Usar el motor legado como respaldo", "falla")
    L.compuerta(1280, 300, "x"); L.texto(1262, 256, "¿Qué decidió\nRanduin?", 10.5, "end")
    L.tarea(1340, 203, 120, 50, "Dejar el pago en revisión"); L.evento(1500, 228, "fin")
    L.tarea(1340, 275, 120, 50, "Autorizar el pago"); L.evento(1600, 300, "fin")
    L.tarea(1340, 347, 120, 50, "Rechazar el pago"); L.evento(1700, 372, "fin")
    # Randuin
    L.tarea(270, 435, 120, 60, "Validar la entrada: se rechaza el número de tarjeta")
    L.compuerta(452, 465, "x"); L.etiqueta(452, 413, "¿En lista negra?", 90)
    L.tarea(520, 435, 120, 60, "Bloquear por regla, sin consultar el modelo")
    L.tarea(520, 535, 120, 60, "Sumar datos del usuario y del dispositivo")
    L.tarea(700, 535, 120, 60, "Aplicar la política de reserva (reglas)", "falla")
    L.tarea(880, 535, 120, 60, "Fijar la decisión con los umbrales")
    L.tarea(1060, 535, 120, 60, "Registrar decisión, razones y versión del modelo")
    L.compuerta(1222, 565, "o"); L.etiqueta(1300, 603, "¿Revisar o bloquear?", 100)
    L.tarea(1640, 535, 140, 60, "Pedir el resumen anonimizado y guardarlo")
    L.evento(1710, 535, "timer"); L.texto(1760, 526, "LLM no responde", 10, color=NARANJA, ancla="middle")
    L.tarea(1640, 435, 140, 60, "Marcar el resumen como degradado", "falla")
    L.evento(1830, 565, "fin"); L.etiqueta(1830, 597, "Resumen guardado", 70, 10)
    L.evento(1580, 465, "fin"); L.etiqueta(1580, 497, "Sin resumen: el analista usa las razones", 120, 10)
    # Modelo
    L.tarea(700, 655, 120, 70, "Calcular la probabilidad y las razones", "ia", "IA")
    L.evento(760, 655, "timer"); L.texto(655, 648, "100 ms sin respuesta", 10, color=NARANJA, ancla="middle")
    # Analista
    L.tarea(1262, 800, 120, 60, "Revisar la cola priorizada, con razones y resumen", "humano", "C1")
    L.compuerta(1422, 830, "x"); L.etiqueta(1385, 893, "¿Es fraude?", 70)
    L.tarea(1490, 770, 120, 50, "Confirmar el bloqueo y etiquetar fraude", "humano")
    L.tarea(1490, 840, 120, 50, "Liberar el pago y etiquetar legítimo", "humano")
    L.evento(1650, 795, "fin"); L.etiqueta(1650, 826, "Etiquetado\ncomo fraude", 80, 10)
    L.evento(1650, 865, "fin"); L.etiqueta(1650, 897, "Etiquetado\ncomo legítimo", 80, 10)
    # Riesgo
    L.evento(860, 975, "inicio"); L.etiqueta(860, 1008, "Cambia el riesgo", 80, 10)
    L.tarea(920, 945, 120, 60, "Ajustar los umbrales sin desplegar código", "humano", "C2")
    L.tarea(1100, 945, 140, 60, "Revisar métricas y falsos positivos cada semana", "humano", "C3")
    L.evento(1290, 975, "fin")
    # LLM
    L.tarea(1640, 1070, 140, 60, "Redactar el resumen en lenguaje común", "llm", "LLM")
    # ------------------------------------------------------------------------------------ flujos
    L.flujo([(190, 135), (190, 210)], "Pedido de pago", (190, 176), "msg", 60)
    L.flujo([(230, 240), (270, 240)])
    L.flujo([(330, 270), (330, 435)])
    L.flujo([(402, 240), (420, 240), (420, 300), (440, 300)], "", None, "falla")
    L.flujo([(560, 300), (1258, 300)], "Decisión del motor legado", (900, 290), "falla")
    L.flujo([(390, 465), (430, 465)])
    L.flujo([(474, 465), (520, 465)], "Sí", (497, 455))
    L.flujo([(640, 465), (1120, 465), (1120, 535)])
    L.flujo([(452, 487), (452, 565), (520, 565)], "No", (470, 555))
    L.flujo([(580, 595), (580, 690), (700, 690)])
    L.flujo([(760, 641), (760, 595)], "", None, "falla")
    L.flujo([(820, 690), (940, 690), (940, 595)])
    L.flujo([(820, 565), (880, 565)], "", None, "falla")
    L.flujo([(1000, 565), (1060, 565)])
    L.flujo([(1180, 565), (1200, 565)])
    L.flujo([(1222, 543), (1222, 300), (1258, 300)], "Siempre", (1222, 360))
    L.flujo([(1244, 565), (1640, 565)], "Si es revisar o bloquear: pedir el resumen", (1440, 555))
    L.flujo([(1222, 587), (1222, 830), (1262, 830)], "Si es revisar o bloquear: a la cola", (1222, 700), "sec", 150)
    L.flujo([(1280, 278), (1280, 228), (1340, 228)], "Revisar", (1305, 217))
    L.flujo([(1302, 300), (1340, 300)], "Aprobar", (1322, 290))
    L.flujo([(1280, 322), (1280, 372), (1340, 372)], "Bloquear", (1305, 388))
    L.flujo([(1460, 228), (1484, 228)]); L.flujo([(1460, 300), (1584, 300)]); L.flujo([(1460, 372), (1684, 372)])
    L.flujo([(1500, 212), (1500, 122)], "", None, "msg")
    L.flujo([(1600, 284), (1600, 122)], "", None, "msg")
    L.flujo([(1700, 356), (1700, 122)], "", None, "msg")
    # resumen del LLM
    L.flujo([(1710, 595), (1710, 1070)], "Pide el resumen, sin datos personales", (1700, 660), "msg", 90)
    L.flujo([(1760, 1070), (1760, 595)], "Devuelve el texto", (1790, 720), "msg", 60)
    L.flujo([(1780, 565), (1814, 565)])
    L.flujo([(1710, 521), (1710, 495)], "", None, "falla")
    L.flujo([(1640, 465), (1596, 465)], "", None, "falla")
    # analista
    L.flujo([(1382, 830), (1400, 830)])
    L.flujo([(1422, 808), (1422, 795), (1490, 795)], "Sí", (1452, 785))
    L.flujo([(1422, 852), (1422, 865), (1490, 865)], "No", (1452, 880))
    L.flujo([(1610, 795), (1634, 795)]); L.flujo([(1610, 865), (1634, 865)])
    # riesgo
    L.flujo([(876, 975), (920, 975)]); L.flujo([(1040, 975), (1100, 975)]); L.flujo([(1240, 975), (1274, 975)])
    L.flujo([(980, 945), (980, 597)], "Umbrales 0,30 y 0,70", (1030, 840), "asoc", 90)
    # ------------------------------------------------------------------------------------ marcas: el dolor del AS-IS al que responde cada paso
    for (x, y, n) in [(698, 722, 1), (1172, 548, 2), (1260, 814, 3), (698, 548, 4), (1488, 782, 6), (1038, 548, 5), (1038, 958, 5)]:
        L.dolor(x, y, n, "verde")
    L.leyenda(24, 1195, [("t", "Tarea"), ("t-ia", "Donde decide el modelo (insignia IA); el LLM solo redacta (insignia LLM)"),
                         ("t-falla", "Camino de falla: reserva, respaldo, resumen degradado"), ("t-humano", "Control humano: C1 analista decide, C2 Riesgo fija umbrales, C3 Riesgo revisa métricas"),
                         ("evento-t", "Temporizador de borde: si no responde a tiempo, sale por el camino de falla"), ("falla", "Flujo de falla"),
                         ("msg", "Flujo de mensaje (entre pools)"), ("asoc", "Dato de configuración: los umbrales no están en el código"), ("resp", "Responde al punto de dolor N del AS-IS")])
    L.texto(900, 1230, "El modelo decide en un solo lugar: calcula la probabilidad y las razones. El LLM solo redacta, después de la decisión, y no decide nada.", 11.5, ancho=700, color="#33475B")
    L.texto(900, 1275, "Si el modelo no responde en 100 ms o Randuin no responde en 150 ms, el cliente igual recibe respuesta: reglas de reserva o motor legado.", 11.5, ancho=700, color="#33475B")
    return L


def main():
    paginas = [as_is(), to_be()]
    (AQUI / "png").mkdir(exist_ok=True)
    import pymupdf
    nombres = ["01-bpmn-as-is", "02-bpmn-to-be"]
    for L, n in zip(paginas, nombres):
        s = L.a_svg()
        (AQUI / "png" / f"{n}.svg").write_text(s, encoding="utf-8", newline="\n")
        doc = pymupdf.open(stream=s.encode("utf-8"), filetype="svg")
        doc[0].get_pixmap(dpi=200).save(AQUI / "png" / f"{n}.png")
        print("listo:", n)
    xml = '<mxfile host="app.diagrams.net" agent="generar_bpmn.py" version="24.0.0" type="device">\n' + "\n".join(L.a_drawio(i + 1) for i, L in enumerate(paginas)) + "\n</mxfile>\n"
    (AQUI / "bpmn-as-is-to-be.drawio").write_text(xml, encoding="utf-8", newline="\n")
    print("drawio ok")


if __name__ == "__main__":
    main()
