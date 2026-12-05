"""Genera el modelo C4 de Randuin (EFT): el .drawio editable con cinco paginas y su exportacion a SVG y PNG.

    python docs/c4/generar_c4.py          ->  docs/c4/arquitectura-c4.drawio  y  docs/c4/png/*.png, *.svg

Las cinco paginas son: nivel 1 (contexto), nivel 2 (contenedores), nivel 3 (componentes del microservicio de IA), nivel 4 (clases del
nucleo de ese componente) y el despliegue con su dimensionamiento. Todo sale de las mismas definiciones de este archivo: el .drawio y las
imagenes no pueden contar historias distintas. Se abre en draw.io (app.diagrams.net) y se edita ahi; si se cambia el diseno del sistema, se
cambia aqui o en draw.io y se vuelve a exportar. Solo hace falta Python y PyMuPDF para los PNG (pip install pymupdf).

Lo que se dibuja es lo que corre hoy (compose.yaml, consola de AWS, repositorio), no lo que se planeo.
"""
from __future__ import annotations

import html
import math
from dataclasses import dataclass, field
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FECHA, VERSION = "02-12-2026", "1.0"

# Colores oficiales de C4 (c4model.com): persona, sistema propio, sistema externo, contenedor y componente.
COLOR = {
    "persona":    ("#08427B", "#073B6F", "#FFFFFF"),
    "sistema":    ("#1168BD", "#0B4884", "#FFFFFF"),
    "externo":    ("#999999", "#6B6B6B", "#FFFFFF"),
    "contenedor": ("#438DD5", "#3C7FC0", "#FFFFFF"),
    "bd":         ("#438DD5", "#3C7FC0", "#FFFFFF"),
    "componente": ("#85BBF0", "#78A8D8", "#000000"),
    "nota":       ("#FFF2B3", "#D6B656", "#000000"),
    "nodo":       ("#FFFFFF", "#7A8CA5", "#1C2430"),
    "clase":      ("#FFFFFF", "#3C7FC0", "#000000"),
}


@dataclass
class Caja:
    id: str
    x: float
    y: float
    w: float
    h: float
    tipo: str
    nombre: str
    tecnologia: str = ""
    resp: str = ""
    lineas: list = field(default_factory=list)     # nodos y notas: lineas de texto libres
    atributos: list = field(default_factory=list)  # clases UML
    metodos: list = field(default_factory=list)
    estereotipo: str = ""                           # clases UML: el componente de nivel 3 al que pertenecen
    punteada: bool = False
    ancho_texto: float = 0                          # nodos: ancho al que se parte el texto (0 = todo el ancho)

    def punto(self, lado: str, frac: float = 0.5):
        if lado == "l":
            return (self.x, self.y + frac * self.h)
        if lado == "r":
            return (self.x + self.w, self.y + frac * self.h)
        if lado == "t":
            return (self.x + frac * self.w, self.y)
        return (self.x + frac * self.w, self.y + self.h)


@dataclass
class Flecha:
    id: str
    origen: str
    destino: str
    texto: str
    puntos: list                                    # de la salida a la llegada, con los giros en medio
    estilo: str = "flujo"                           # flujo | usa | composicion
    pos: float = 0.5                                # donde va la etiqueta, como fraccion del recorrido


@dataclass
class Diagrama:
    nombre: str
    titulo: str
    ancho: int
    alto: int
    cajas: list
    flechas: list
    leyenda: list                                   # [(tipo, texto), ...]
    nota_pie: str = ""


# ----------------------------------------------------------------------------------------------------------------------- texto
def partir(texto: str, ancho: float, tam: float, negrita: bool = False) -> list[str]:
    """Parte un texto en lineas que quepan en `ancho` (estimando el ancho de cada letra)."""
    ch = tam * (0.58 if negrita else 0.53)
    maximo = max(4, int(ancho / ch))
    lineas, actual = [], ""
    for palabra in texto.split():
        prueba = f"{actual} {palabra}".strip()
        if len(prueba) <= maximo or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas or [""]


def esc(s: str) -> str:
    return html.escape(s, quote=True)


# ------------------------------------------------------------------------------------------------------------------------- SVG
def punta(pts, abierta: bool) -> str:
    """La punta de una flecha, dibujada a mano (los marcadores SVG no los respetan todos los visores)."""
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    dx, dy = _dir((x0, y0), (x1, y1))
    px, py = -dy, dx
    bx, by = x1 - dx * 11, y1 - dy * 11
    if abierta:
        return (f'<path d="M {bx + px * 5.5:.1f},{by + py * 5.5:.1f} L {x1:.1f},{y1:.1f} L {bx - px * 5.5:.1f},{by - py * 5.5:.1f}" '
                f'fill="none" stroke="#3B4558" stroke-width="1.6"/>')
    return (f'<polygon points="{x1:.1f},{y1:.1f} {bx + px * 5:.1f},{by + py * 5:.1f} {bx - px * 5:.1f},{by - py * 5:.1f}" fill="#3B4558" stroke="#3B4558"/>')


def rombo(x, y, dx, dy) -> str:
    px, py = -dy, dx
    a = (x + dx * 14, y + dy * 14)
    return (f'<polygon points="{x:.1f},{y:.1f} {x + dx * 7 + px * 5:.1f},{y + dy * 7 + py * 5:.1f} {a[0]:.1f},{a[1]:.1f} '
            f'{x + dx * 7 - px * 5:.1f},{y + dy * 7 - py * 5:.1f}" fill="#3B4558" stroke="#3B4558"/>')


def svg_flecha(p: Flecha, cajas: dict) -> str:
    pts = p.puntos
    d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    extra = ' stroke-dasharray="6 4"' if p.estilo == "usa" else ""
    s = f'<path d="{d}" fill="none" stroke="#3B4558" stroke-width="1.6"{extra}/>'
    if p.estilo == "composicion":
        x, y = pts[0]
        dx, dy = _dir(pts[0], pts[1])
        s += rombo(x, y, dx, dy)
    else:
        s += punta(pts, p.estilo == "usa")
    if p.texto:
        mx, my = punto_medio(pts, p.pos)
        lineas = p.texto.split("\n")
        w = max(len(l) for l in lineas) * 6.1 + 10
        h = len(lineas) * 14 + 4
        s += f'<rect x="{mx - w / 2:.1f}" y="{my - h / 2:.1f}" width="{w:.1f}" height="{h}" fill="#FFFFFF" fill-opacity="0.95"/>'
        for i, l in enumerate(lineas):
            s += (f'<text x="{mx:.1f}" y="{my - h / 2 + 13 + i * 14:.1f}" text-anchor="middle" font-size="11.5" fill="#3B4558" '
                  f'font-family="Helvetica, Arial, sans-serif">{esc(l)}</text>')
    return s


def _dir(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1
    return dx / n, dy / n


def punto_medio(pts, frac=0.5):
    """El punto que esta a `frac` del recorrido (por longitud; 0,5 = la mitad, donde pone draw.io la etiqueta de una flecha)."""
    tramos = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    mitad = sum(tramos) * frac
    for i, t in enumerate(tramos):
        if mitad <= t or i == len(tramos) - 1:
            f = mitad / t if t else 0
            return (pts[i][0] + f * (pts[i + 1][0] - pts[i][0]), pts[i][1] + f * (pts[i + 1][1] - pts[i][1]))
        mitad -= t
    return pts[0]


def alto_clase(c: Caja) -> float:
    na = max(1, sum(len(partir(a, c.w - 16, 11.5)) for a in c.atributos))
    nm = max(1, sum(len(partir(m, c.w - 16, 11.5)) for m in c.metodos))
    return (46 if c.estereotipo else 30) + 16 + (na + nm) * 14.5


def svg_caja(c: Caja) -> str:
    fondo, borde, texto = COLOR.get(c.tipo, COLOR["nodo"])
    fam = 'font-family="Helvetica, Arial, sans-serif"'
    if c.tipo == "nodo":
        dash = ' stroke-dasharray="7 5"' if c.punteada else ""
        s = f'<rect x="{c.x}" y="{c.y}" width="{c.w}" height="{c.h}" rx="8" fill="{fondo}" fill-opacity="0.35" stroke="{borde}" stroke-width="1.6"{dash}/>'
        y = c.y + 18
        s += f'<text x="{c.x + 12}" y="{y}" font-size="13.5" font-weight="bold" fill="{texto}" {fam}>{esc(c.nombre)}</text>'
        for l in c.lineas:
            for sub in partir(l, (c.ancho_texto or c.w - 24), 11.5):
                y += 15
                s += f'<text x="{c.x + 12}" y="{y}" font-size="11.5" fill="#4A5568" {fam}>{esc(sub)}</text>'
        return s
    if c.tipo == "nota":
        s = f'<rect x="{c.x}" y="{c.y}" width="{c.w}" height="{c.h}" fill="{fondo}" stroke="{borde}" stroke-width="1.2"/>'
        y = c.y + 18
        if c.nombre:
            s += f'<text x="{c.x + 10}" y="{y}" font-size="12.5" font-weight="bold" fill="#000" {fam}>{esc(c.nombre)}</text>'
            y += 16
        for l in c.lineas:
            for sub in partir(l, c.w - 20, 11.5):
                s += f'<text x="{c.x + 10}" y="{y}" font-size="11.5" fill="#000" {fam}>{esc(sub)}</text>'
                y += 14.5
        return s
    if c.tipo == "clase":
        c.h = alto_clase(c)
        lineas_a = [l for a in c.atributos for l in partir(a, c.w - 16, 11.5)]
        lineas_m = [l for m in c.metodos for l in partir(m, c.w - 16, 11.5)]
        alto_cab = 46 if c.estereotipo else 30
        s = f'<rect x="{c.x}" y="{c.y}" width="{c.w}" height="{c.h}" fill="#FFFFFF" stroke="{borde}" stroke-width="1.6"/>'
        s += f'<rect x="{c.x}" y="{c.y}" width="{c.w}" height="{alto_cab}" fill="#DCEBFA" stroke="{borde}" stroke-width="1.6"/>'
        y = c.y + 15
        if c.estereotipo:
            s += f'<text x="{c.x + c.w / 2}" y="{y}" text-anchor="middle" font-size="10.5" font-style="italic" fill="#33475B" {fam}>{esc(c.estereotipo)}</text>'
            y += 17
        s += f'<text x="{c.x + c.w / 2}" y="{y}" text-anchor="middle" font-size="14" font-weight="bold" fill="#000" {fam}>{esc(c.nombre)}</text>'
        y = c.y + alto_cab + 15
        for l in lineas_a:
            s += f'<text x="{c.x + 8}" y="{y}" font-size="11.5" fill="#000" {fam}>{esc(l)}</text>'
            y += 14.5
        corte = c.y + alto_cab + 8 + max(1, len(lineas_a)) * 14.5
        s += f'<line x1="{c.x}" y1="{corte}" x2="{c.x + c.w}" y2="{corte}" stroke="{borde}" stroke-width="1.4"/>'
        y = corte + 15
        for l in lineas_m:
            s += f'<text x="{c.x + 8}" y="{y}" font-size="11.5" fill="#000" {fam}>{esc(l)}</text>'
            y += 14.5
        return s
    if c.tipo == "bd":
        ry = 11
        s = (f'<path d="M {c.x},{c.y + ry} A {c.w / 2},{ry} 0 0 1 {c.x + c.w},{c.y + ry} V {c.y + c.h - ry} '
             f'A {c.w / 2},{ry} 0 0 1 {c.x},{c.y + c.h - ry} Z" fill="{fondo}" stroke="{borde}" stroke-width="1.6"/>'
             f'<path d="M {c.x},{c.y + ry} A {c.w / 2},{ry} 0 0 0 {c.x + c.w},{c.y + ry}" fill="none" stroke="{borde}" stroke-width="1.6"/>')
        y0 = c.y + 2 * ry
    else:
        s = f'<rect x="{c.x}" y="{c.y}" width="{c.w}" height="{c.h}" rx="9" fill="{fondo}" stroke="{borde}" stroke-width="1.6"/>'
        y0 = c.y + 4
    etiqueta = {"persona": "[Persona]", "sistema": "[Sistema de software]", "externo": "[Sistema externo]"}.get(c.tipo, c.tecnologia)
    bloques = [(l, 14, True) for l in partir(c.nombre, c.w - 18, 14, True)]
    if etiqueta:
        bloques += [(l, 11.5, False) for l in partir(etiqueta, c.w - 18, 11.5)]
    if c.resp:
        bloques += [(l, 11.5, False) for l in partir(c.resp, c.w - 18, 11.5)]
    total = sum(b[1] + 3 for b in bloques)
    y = y0 + ((c.y + c.h - y0) - total) / 2 + 11
    for l, tam, neg in bloques:
        s += (f'<text x="{c.x + c.w / 2}" y="{y:.1f}" text-anchor="middle" font-size="{tam}" '
              f'{"font-weight=\"bold\" " if neg else ""}fill="{texto}" {fam}>{esc(l)}</text>')
        y += tam + 3
    return s


def svg(d: Diagrama) -> str:
    cajas = {c.id: c for c in d.cajas}
    partes = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{d.ancho}" height="{d.alto}" viewBox="0 0 {d.ancho} {d.alto}">',
              f'<rect width="{d.ancho}" height="{d.alto}" fill="#FFFFFF"/>',
              f'<text x="24" y="30" font-size="16" font-weight="bold" fill="#1C2430" font-family="Helvetica, Arial, sans-serif">{esc(d.titulo)}</text>']
    for c in d.cajas:
        if c.tipo == "nodo":
            partes.append(svg_caja(c))
    for c in d.cajas:
        if c.tipo != "nodo":
            partes.append(svg_caja(c))
    for f in d.flechas:
        partes.append(svg_flecha(f, cajas))
    # leyenda
    lx, ly = 24, d.alto - 28 - 22 * len(d.leyenda)
    partes.append(f'<text x="{lx}" y="{ly - 8}" font-size="12.5" font-weight="bold" fill="#1C2430" font-family="Helvetica, Arial, sans-serif">Leyenda</text>')
    for i, (tipo, texto) in enumerate(d.leyenda):
        yy = ly + i * 22
        if tipo == "flecha":
            partes.append(f'<path d="M {lx} {yy + 7} L {lx + 30} {yy + 7}" stroke="#3B4558" stroke-width="1.6"/>' + punta([(lx, yy + 7), (lx + 30, yy + 7)], False))
        elif tipo == "usa":
            partes.append(f'<path d="M {lx} {yy + 7} L {lx + 30} {yy + 7}" stroke="#3B4558" stroke-width="1.6" stroke-dasharray="6 4"/>' + punta([(lx, yy + 7), (lx + 30, yy + 7)], True))
        elif tipo == "composicion":
            partes.append(f'<path d="M {lx} {yy + 7} L {lx + 30} {yy + 7}" stroke="#3B4558" stroke-width="1.6"/>' + rombo(lx, yy + 7, 1, 0))
        elif tipo == "frontera":
            partes.append(f'<rect x="{lx}" y="{yy}" width="30" height="14" rx="4" fill="none" stroke="#444" stroke-width="1.4" stroke-dasharray="6 4"/>')
        else:
            fondo, borde, _ = COLOR[tipo]
            partes.append(f'<rect x="{lx}" y="{yy}" width="30" height="14" rx="3" fill="{fondo}" stroke="{borde}"/>')
        partes.append(f'<text x="{lx + 40}" y="{yy + 11}" font-size="11.5" fill="#1C2430" font-family="Helvetica, Arial, sans-serif">{esc(texto)}</text>')
    if d.nota_pie:
        partes.append(f'<text x="{d.ancho - 24}" y="{d.alto - 12}" text-anchor="end" font-size="11" fill="#5A6678" '
                      f'font-family="Helvetica, Arial, sans-serif">{esc(d.nota_pie)}</text>')
    partes.append("</svg>")
    return "\n".join(partes)


# --------------------------------------------------------------------------------------------------------------------- draw.io
def estilo_drawio(c: Caja) -> str:
    fondo, borde, texto = COLOR.get(c.tipo, COLOR["nodo"])
    base = f"html=1;whiteSpace=wrap;fontSize=12;fontColor={texto};fillColor={fondo};strokeColor={borde};"
    if c.tipo == "bd":
        return base + "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=11;"
    if c.tipo == "nodo":
        return (f"html=1;whiteSpace=wrap;fontSize=12;fontColor={texto};fillColor=none;strokeColor={borde};rounded=1;arcSize=2;"
                f"{'dashed=1;' if c.punteada else ''}verticalAlign=top;align=left;spacingLeft=8;spacingTop=2;"
                f"{'spacingRight=%d;' % max(0, c.w - c.ancho_texto - 12) if c.ancho_texto else ''}")
    if c.tipo == "nota":
        return base + "align=left;verticalAlign=top;spacingLeft=6;"
    if c.tipo == "clase":
        return base + "align=left;verticalAlign=top;spacing=0;"
    return base + "rounded=1;arcSize=8;"


def valor_drawio(c: Caja) -> str:
    fondo, borde, texto = COLOR.get(c.tipo, COLOR["nodo"])
    if c.tipo == "nodo":
        cuerpo = "".join(f'<br><font style="font-size:11px" color="#4A5568">{esc(l)}</font>' for l in c.lineas)
        return f"<b>{esc(c.nombre)}</b>{cuerpo}"
    if c.tipo == "nota":
        cuerpo = "<br>".join(esc(l) for l in c.lineas)
        return (f"<b>{esc(c.nombre)}</b><br>" if c.nombre else "") + cuerpo
    if c.tipo == "clase":
        cab = (f'<i style="font-size:10px">{esc(c.estereotipo)}</i><br>' if c.estereotipo else "") + f"<b>{esc(c.nombre)}</b>"
        at = "<br>".join(esc(a) for a in c.atributos) or "&nbsp;"
        me = "<br>".join(esc(m) for m in c.metodos) or "&nbsp;"
        return (f'<div style="text-align:center;background:#DCEBFA;padding:3px">{cab}</div><hr size="1" style="margin:0">'
                f'<div style="padding:3px 6px;font-size:11px">{at}</div><hr size="1" style="margin:0"><div style="padding:3px 6px;font-size:11px">{me}</div>')
    etiqueta = {"persona": "[Persona]", "sistema": "[Sistema de software]", "externo": "[Sistema externo]"}.get(c.tipo, c.tecnologia)
    return (f"<b>{esc(c.nombre)}</b>" + (f"<br>{esc(etiqueta)}" if etiqueta else "") + (f"<br>{esc(c.resp)}" if c.resp else ""))


def anclaje(caja: Caja, punto):
    fx = min(1, max(0, (punto[0] - caja.x) / caja.w))
    fy = min(1, max(0, (punto[1] - caja.y) / caja.h))
    return fx, fy


def drawio_pagina(d: Diagrama, indice: int) -> str:
    cajas = {c.id: c for c in d.cajas}
    celdas = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>',
              f'<mxCell id="titulo" value="{esc(d.titulo)}" style="text;html=1;fontSize=16;fontStyle=1;align=left;verticalAlign=middle;" vertex="1" parent="1">'
              f'<mxGeometry x="24" y="10" width="{d.ancho - 48}" height="30" as="geometry"/></mxCell>']
    orden = [c for c in d.cajas if c.tipo == "nodo"] + [c for c in d.cajas if c.tipo != "nodo"]
    for c in orden:
        celdas.append(f'<mxCell id="{c.id}" value="{esc(valor_drawio(c))}" style="{estilo_drawio(c)}" vertex="1" parent="1">'
                      f'<mxGeometry x="{c.x}" y="{c.y}" width="{c.w}" height="{c.h}" as="geometry"/></mxCell>')
    for f in d.flechas:
        o, t = cajas[f.origen], cajas[f.destino]
        ex, ey = anclaje(o, f.puntos[0])
        nx, ny = anclaje(t, f.puntos[-1])
        if f.estilo == "usa":
            marca = "endArrow=open;endFill=0;dashed=1;"
        elif f.estilo == "composicion":
            marca = "startArrow=diamondThin;startFill=1;startSize=14;endArrow=none;"
        else:
            marca = "endArrow=block;endFill=1;"
        medios = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in f.puntos[1:-1])
        celdas.append(
            f'<mxCell id="{f.id}" value="{esc(f.texto.replace(chr(10), "<br>"))}" style="html=1;rounded=0;strokeColor=#3B4558;strokeWidth=1.6;'
            f'fontSize=11;fontColor=#3B4558;labelBackgroundColor=#FFFFFF;{marca}exitX={ex:.4f};exitY={ey:.4f};exitDx=0;exitDy=0;'
            f'entryX={nx:.4f};entryY={ny:.4f};entryDx=0;entryDy=0;" edge="1" parent="1" source="{f.origen}" target="{f.destino}">'
            f'<mxGeometry relative="1" as="geometry"><Array as="points">{medios}</Array></mxGeometry></mxCell>')
    # leyenda
    lx, ly = 24, d.alto - 28 - 22 * len(d.leyenda)
    celdas.append(f'<mxCell id="ley-t" value="Leyenda" style="text;html=1;fontStyle=1;fontSize=12;align=left;" vertex="1" parent="1">'
                  f'<mxGeometry x="{lx}" y="{ly - 22}" width="120" height="18" as="geometry"/></mxCell>')
    for i, (tipo, texto) in enumerate(d.leyenda):
        yy = ly + i * 22
        if tipo in ("flecha", "usa", "composicion"):
            marca = {"flecha": "endArrow=block;endFill=1;", "usa": "endArrow=open;endFill=0;dashed=1;",
                     "composicion": "startArrow=diamondThin;startFill=1;startSize=14;endArrow=none;"}[tipo]
            celdas.append(f'<mxCell id="ley-{i}" style="html=1;strokeColor=#3B4558;strokeWidth=1.6;{marca}" edge="1" parent="1">'
                          f'<mxGeometry relative="1" as="geometry"><mxPoint x="{lx}" y="{yy + 7}" as="sourcePoint"/>'
                          f'<mxPoint x="{lx + 30}" y="{yy + 7}" as="targetPoint"/></mxGeometry></mxCell>')
        else:
            if tipo == "frontera":
                est = "rounded=1;arcSize=20;fillColor=none;strokeColor=#444444;dashed=1;html=1;"
            else:
                fondo, borde, _ = COLOR[tipo]
                est = f"rounded=1;arcSize=15;fillColor={fondo};strokeColor={borde};html=1;"
            celdas.append(f'<mxCell id="ley-{i}" value="" style="{est}" vertex="1" parent="1">'
                          f'<mxGeometry x="{lx}" y="{yy}" width="30" height="14" as="geometry"/></mxCell>')
        celdas.append(f'<mxCell id="ley-x{i}" value="{esc(texto)}" style="text;html=1;fontSize=11;align=left;verticalAlign=middle;" vertex="1" parent="1">'
                      f'<mxGeometry x="{lx + 40}" y="{yy - 2}" width="520" height="18" as="geometry"/></mxCell>')
    cuerpo = "\n        ".join(celdas)
    return (f'  <diagram name="{esc(d.nombre)}" id="pagina-{indice}">\n'
            f'    <mxGraphModel dx="{d.ancho}" dy="{d.alto}" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" '
            f'pageScale="1" pageWidth="{d.ancho}" pageHeight="{d.alto}" math="0" shadow="0">\n'
            f'      <root>\n        {cuerpo}\n      </root>\n    </mxGraphModel>\n  </diagram>')


def drawio(diagramas: list[Diagrama]) -> str:
    paginas = "\n".join(drawio_pagina(d, i + 1) for i, d in enumerate(diagramas))
    return f'<mxfile host="app.diagrams.net" agent="generar_c4.py" version="24.0.0" type="device">\n{paginas}\n</mxfile>\n'


# ======================================================================================================================
#                                                       Los diagramas
# ======================================================================================================================
def flecha(id_, o, d, texto, lado_o, frac_o, lado_d, frac_d, via=(), estilo="flujo", pos=0.5):
    return Flecha(id_, o.id, d.id, texto, [o.punto(lado_o, frac_o), *via, d.punto(lado_d, frac_d)], estilo, pos)


def nivel1() -> Diagrama:
    analista = Caja("analista", 90, 70, 230, 96, "persona", "Analista de fraude", resp="Revisa lo marcado y decide qué hacer con cada caso")
    riesgo = Caja("riesgo", 420, 70, 230, 96, "persona", "Gerencia de Riesgo", resp="Fija los umbrales y vigila las métricas")
    auditor = Caja("auditor", 750, 70, 230, 96, "persona", "Auditor y Cumplimiento", resp="Reconstruye cualquier decisión pasada")
    sistema = Caja("randuin", 420, 330, 230, 130, "sistema", "Randuin", resp="Decide cada transacción de Kipu Pagos antes de autorizarla: aprobar, revisar o bloquear, con sus razones")
    core = Caja("core", 60, 340, 230, 110, "externo", "Core de Pagos", resp="Procesa cada pago y pide la decisión antes de autorizarlo")
    legacy = Caja("legacy", 60, 560, 230, 96, "externo", "Motor de reglas legado", resp="El motor actual (Java): respaldo del core")
    nvidia = Caja("nvidia", 780, 340, 230, 110, "externo", "API de NVIDIA", resp="Modelo de lenguaje que redacta el resumen para el analista")
    cajas = [analista, riesgo, auditor, sistema, core, legacy, nvidia]
    flechas = [
        flecha("f1", analista, sistema, "Revisa la cola de transacciones\nmarcadas [HTTPS]", "b", 0.5, "t", 0.15, via=[(205, 245), (455, 245)]),
        flecha("f2", riesgo, sistema, "Ajusta los umbrales y\nmira las métricas [HTTPS]", "b", 0.5, "t", 0.5),
        flecha("f3", auditor, sistema, "Consulta una decisión\npasada [HTTPS]", "b", 0.5, "t", 0.85, via=[(865, 245), (615, 245)]),
        flecha("f4", core, sistema, "Pide la decisión de cada\ntransacción [HTTPS/JSON]", "r", 0.5, "l", 0.5),
        flecha("f5", sistema, nvidia, "Pide el resumen\nanonimizado [HTTPS/JSON]", "r", 0.5, "l", 0.5),
        flecha("f6", core, legacy, "Usa de respaldo si Randuin no\nresponde en 150 ms [interno]", "b", 0.5, "t", 0.5),
    ]
    nota = Caja("nota1", 700, 560, 300, 96, "nota", "Qué no se dibuja", lineas=[
        "AWS es donde corre el sistema: aparece en el despliegue. EP2 dibujaba además el almacén de datos, el servicio de identidad y las "
        "listas de sanciones; no están conectados a lo que corre hoy, así que no van."])
    cajas.append(nota)
    return Diagrama("Nivel 1 - Contexto", f"Nivel 1 · Diagrama de contexto · Alcance: sistema Randuin (Kipu Pagos, caso 3) · {FECHA} · Versión {VERSION}",
                    1100, 800, cajas, flechas, [("persona", "Persona (interesado del caso)"), ("sistema", "Sistema que construimos"),
                                                ("externo", "Sistema externo o existente"), ("flecha", "Verbo y protocolo")])


def nivel2() -> Diagrama:
    W, H = 190, 100
    X = [50, 360, 670, 980]
    persona = lambda i, x, nombre, resp: Caja(i, x, 50, W, 84, "persona", nombre, resp=resp)
    analista = persona("analista", X[0], "Analista de fraude", "Revisa la cola")
    riesgo = persona("riesgo", X[1], "Gerencia de Riesgo", "Ajusta umbrales")
    auditor = persona("auditor", X[2], "Auditor y Cumplimiento", "Reconstruye decisiones")
    core = Caja("core", X[3], 50, W, 84, "externo", "Core de Pagos", resp="Pide la decisión de cada pago")
    frontera = Caja("frontera", 30, 150, 1170, 850, "nodo", "", punteada=True)
    apigw = Caja("apigw", 50, 200, 1120, 60, "contenedor", "API Gateway (randuin-eft)", "[Container: AWS API Gateway, HTTP API]", "Entrega HTTPS al sistema")
    R1, R2, R3 = 320, 540, 760
    caddy = Caja("caddy", X[0], R1, W, H, "contenedor", "Caddy (caddy)", "[Container: Caddy 2]", "Termina HTTPS y reenvía")
    gateway = Caja("gateway", X[1], R1, W, H, "contenedor", "Gateway (gateway)", "[Container: Node.js]", "Exige la clave, limita y enruta")
    front = Caja("front", X[2], R1, W, H, "contenedor", "Front (front)", "[Container: HTML, CSS y JavaScript, nginx]", "Evaluar, cola, dashboard y métricas")
    rabbit = Caja("rabbit", X[0], R2, W, H, "contenedor", "Cola de mensajes (rabbitmq)", "[Container: RabbitMQ 3.13]", "Guarda los pedidos de resumen")
    dominio = Caja("dominio", X[1], R2, W, H, "contenedor", "Microservicio de dominio (dominio)", "[Container: FastAPI, Python]", "Decide, guarda y expone las rutas")
    ia = Caja("ia", X[2], R2, W, H, "contenedor", "Microservicio de IA (ia) ×2", "[Container: FastAPI, Python, boto3]", "Invoca el modelo y calcula las razones")
    sm = Caja("sm", X[3], R2, W, H, "contenedor", "Endpoint de SageMaker (randuin-fraude)", "[Container: TensorFlow Serving, serverless]", "La red neuronal 64-32")
    worker = Caja("worker", X[0], R3, W, H, "contenedor", "Worker LLM (worker)", "[Container: Python, pika, httpx]", "Anonimiza y pide el resumen")
    pg = Caja("pg", X[1], R3, W, H, "bd", "Base de datos (postgres)", "[Container: PostgreSQL 16]", "Predicciones, umbrales, lista negra")
    s3 = Caja("s3", X[3], R3, W, H, "bd", "Bucket de S3", "[Container: Amazon S3]", "Datos de entrenamiento y modelo")
    carga = Caja("carga", X[1], 910, W, 70, "contenedor", "Carga de datos (carga-datos)", "[Container: Python, psycopg]", "Carga los CSV, una vez")
    nvidia = Caja("nvidia", X[0], 1050, W, 84, "externo", "API de NVIDIA", resp="Redacta el resumen")
    cajas = [analista, riesgo, auditor, core, frontera, apigw, caddy, gateway, front, rabbit, dominio, ia, sm, worker, pg, s3, carga, nvidia]
    fl = [
        Flecha("f1", "analista", "apigw", "Usa el front\n[HTTPS]", [analista.punto("b"), (analista.x + W / 2, 200)]),
        Flecha("f2", "riesgo", "apigw", "Usa el front\n[HTTPS]", [riesgo.punto("b"), (riesgo.x + W / 2, 200)]),
        Flecha("f3", "auditor", "apigw", "Usa el front\n[HTTPS]", [auditor.punto("b"), (auditor.x + W / 2, 200)]),
        Flecha("f4", "core", "apigw", "Pide la decisión\n[HTTPS/JSON]", [core.punto("b"), (core.x + W / 2, 200)]),
        Flecha("f5", "apigw", "caddy", "Reenvía todo\n[HTTPS]", [(caddy.x + W / 2, 260), caddy.punto("t")]),
        flecha("f6", caddy, gateway, "Reenvía\n[HTTP]", "r", 0.5, "l", 0.5),
        flecha("f7", gateway, front, "Sirve la página\n[HTTP]", "r", 0.5, "l", 0.5),
        flecha("f8", gateway, dominio, "Reenvía /api/*\n[HTTP/JSON]", "b", 0.15, "t", 0.15, pos=0.35),
        flecha("f9", dominio, gateway, "Pide la\npredicción\n[HTTP/JSON]", "t", 0.7, "b", 0.7, pos=0.6),
        flecha("f10", gateway, ia, "Reenvía la predicción\n[HTTP/JSON]", "r", 0.9, "l", 0.3, via=[(610, 410), (610, 570)]),
        flecha("f11", ia, sm, "Invoca el\nendpoint\n[HTTPS, boto3]", "r", 0.5, "l", 0.5),
        flecha("f12", dominio, pg, "Lee y guarda las\ndecisiones [SQL]", "b", 0.75, "t", 0.75),
        flecha("f13", dominio, rabbit, "Publica el\npedido [AMQP]", "l", 0.5, "r", 0.5),
        flecha("f14", worker, rabbit, "Consume el\npedido [AMQP]", "t", 0.3, "b", 0.3),
        flecha("f15", worker, dominio, "Entrega el texto\n[HTTP/JSON]", "t", 0.85, "b", 0.2, via=[(worker.x + 0.85 * W, 700), (dominio.x + 0.2 * W, 700)]),
        flecha("f16", worker, nvidia, "Pide el resumen anonimizado\n[HTTPS/JSON]", "b", 0.5, "t", 0.5),
        flecha("f17", carga, pg, "Carga los CSV\ntratados [SQL]", "t", 0.5, "b", 0.5),
        flecha("f18", s3, sm, "Entrega el modelo\nal crear el endpoint\n[HTTPS]", "t", 0.5, "b", 0.5),
    ]
    return Diagrama("Nivel 2 - Contenedores", f"Nivel 2 · Diagrama de contenedores · Alcance: sistema Randuin completo, tal como está desplegado · {FECHA} · Versión {VERSION}",
                    1260, 1300, cajas, fl, [("persona", "Persona"), ("externo", "Sistema externo"), ("contenedor", "Contenedor (lo que corre por separado)"),
                                            ("frontera", "Límite del sistema"), ("flecha", "Verbo y protocolo")],
                    "En C4, «contenedor» no es un contenedor Docker: es todo lo que se ejecuta por separado")


def nivel3() -> Diagrama:
    W, H = 230, 104
    frontera = Caja("frontera", 380, 60, 760, 640, "nodo", "Microservicio de IA (ia)  ·  [Container: FastAPI, Python, boto3]", punteada=True)
    router = Caja("router", 410, 120, W, H, "componente", "Router", "[Component: FastAPI · main.py]", "Expone POST /predict y /predict/lote, GET /health y /modelo")
    contrato = Caja("contrato", 870, 120, W, H, "componente", "Contrato de datos", "[Component: Pydantic · esquemas.py]", "Valida la entrada (422) y da forma a la respuesta")
    predictor = Caja("predictor", 410, 330, W, H, "componente", "Predictor de SageMaker", "[Component: Python, boto3 · modelo.py]", "Invoca el endpoint y calcula la probabilidad y las razones")
    vector = Caja("vector", 870, 330, W, H, "componente", "Vectorizador", "[Component: Python · modelo.py]", "Convierte una transacción en las 10 columnas de la red")
    ref = Caja("ref", 870, 540, W, H, "componente", "Referencia del entrenamiento", "[Component: JSON · referencia.json]", "Valores típicos y estadísticas del entrenamiento")
    falla = Caja("falla", 410, 540, W, H, "componente", "Manejo de falla", "[Component: FastAPI · main.py]", "Si SageMaker no responde, el servicio devuelve 503 y sigue sano")
    gateway = Caja("gateway", 30, 120, 220, H, "contenedor", "Gateway (gateway)", "[Container: Node.js]", "Reparte entre las réplicas de ia")
    sm = Caja("sm", 30, 540, 220, H, "contenedor", "Endpoint de SageMaker (randuin-fraude)", "[Container: TensorFlow Serving, serverless]", "La red neuronal 64-32")
    cajas = [frontera, router, contrato, predictor, vector, ref, falla, gateway, sm]
    fl = [
        flecha("f1", gateway, router, "Reenvía la predicción\n[HTTP/JSON]", "r", 0.5, "l", 0.5),
        flecha("f2", router, contrato, "Valida y arma la respuesta\n[llamada Python]", "r", 0.5, "l", 0.5),
        flecha("f3", router, predictor, "Pide la predicción\ncon razones\n[llamada Python]", "b", 0.5, "t", 0.5),
        flecha("f4", predictor, vector, "Convierte la fila\n[llamada Python]", "r", 0.5, "l", 0.5),
        flecha("f5", predictor, ref, "Lee los valores típicos\n[llamada Python]", "r", 0.9, "l", 0.5, via=[(755, 424), (755, 592)]),
        flecha("f6", predictor, falla, "Lanza ErrorModelo\n[excepción Python]", "b", 0.5, "t", 0.5),
        flecha("f7", predictor, sm, "Invoca el endpoint\n[HTTPS, boto3]", "l", 0.5, "t", 0.5, via=[(140, 382)]),
    ]
    nota = Caja("nota3", 380, 730, 760, 100, "nota", "Por qué este contenedor", lineas=[
        "Es donde está la decisión técnica que se defiende: la IA llama a SageMaker con un solo pedido de 8 filas (la transacción y 7 variantes) para "
        "obtener la probabilidad y las razones por oclusión, y si el endpoint no responde, falla sin tumbar el servicio: el dominio aplica entonces su "
        "política de reserva. Las flechas que cruzan el límite son las mismas del nivel 2."])
    cajas.append(nota)
    return Diagrama("Nivel 3 - Componentes (IA)", f"Nivel 3 · Diagrama de componentes · Alcance: contenedor Microservicio de IA (ia) · {FECHA} · Versión {VERSION}",
                    1180, 880, cajas, fl, [("componente", "Componente (módulo con una responsabilidad)"), ("contenedor", "Contenedor vecino"),
                                           ("frontera", "Límite del contenedor"), ("flecha", "Verbo y protocolo")])


def nivel4() -> Diagrama:
    def clase(*a, **k):
        c = Caja(*a, **k)
        c.h = alto_clase(c)
        return c
    modelo = clase("modelo", 40, 90, 400, 0, "clase", "Modelo", estereotipo="«componente: Predictor de SageMaker»", atributos=[
        "metadata: dict", "_version: str | None", "_estado: str = \"sin consultar\"", "_runtime_cliente: sagemaker-runtime (boto3)",
        "_sagemaker_cliente: sagemaker (boto3)"], metodos=[
        "cargar(refrescar_en_segundo_plano: bool = True) -> None", "refrescar() -> None",
        "probabilidades(filas: list[dict]) -> list[float]", "predecir_con_razones(fila: dict) -> tuple[float, list[dict]]",
        "nivel(p: float) -> str", "cargado: bool (propiedad)", "version: str | None (propiedad)"])
    error = clase("error", 40, 440, 400, 0, "clase", "ErrorModelo", estereotipo="«componente: Manejo de falla»",
                  atributos=["(sin atributos propios; hereda de Exception)"], metodos=["(sin métodos propios)"])
    trans = clase("trans", 660, 90, 400, 0, "clase", "Transaccion", estereotipo="«componente: Contrato de datos»", atributos=[
        "monto_usd: float", "hora_local: int", "intentos_previos_1h: int = 0", "dispositivo_usuarios_distintos: int = -1", "sin_dispositivo: bool = False",
        "pais_extranjero: bool = False", "canal: Literal[\"app\", \"web\", \"pos\", \"api\"]", "transaccion_id: str | None"], metodos=["a_fila() -> dict"])
    pred = clase("pred", 660, 400, 400, 0, "clase", "Prediccion", estereotipo="«componente: Contrato de datos»", atributos=[
        "transaccion_id: str | None", "score: float", "prediccion: Literal[\"fraude\", \"legitima\"]", "nivel_riesgo: Literal[\"bajo\", \"medio\", \"alto\"]",
        "umbral: float", "razones: list[Razon]", "modelo_version: str", "replica: str", "latencia_ms: float"], metodos=[])
    razon = clase("razon", 660, 700, 400, 0, "clase", "Razon", estereotipo="«componente: Contrato de datos»", atributos=[
        "variable: str", "valor: float | str", "efecto: Literal[\"sube\", \"baja\"]", "aporte: float", "condicion: str"], metodos=[])
    nota = Caja("nota4", 40, 600, 400, 130, "nota", "Lo que no aparece", lineas=[
        "El Router y el Manejo de falla (el handler) son funciones de módulo, no clases. El Vectorizador es la función vectorizar(fila) -> "
        "list[float] y la Referencia es el archivo referencia.json. Solo se dibuja el núcleo: lo que se programó como clase."])
    cajas = [modelo, error, trans, pred, razon, nota]
    y_a = trans.y + 96
    fl = [
        Flecha("f1", "modelo", "error", "lanza cuando\nSageMaker no responde", [modelo.punto("b", 0.5), error.punto("t", 0.5)], "usa"),
        Flecha("f2", "trans", "modelo", "a_fila() entrega\nel dict que recibe\npredecir_con_razones", [(trans.x, y_a), (modelo.x + modelo.w, y_a)], "usa"),
        Flecha("f3", "pred", "razon", "razones: list[Razon]", [pred.punto("b", 0.5), razon.punto("t", 0.5)], "composicion"),
    ]
    return Diagrama("Nivel 4 - Código (clases)", f"Nivel 4 · Diagrama de clases · Alcance: núcleo del Microservicio de IA (Predictor, Contrato, Manejo de falla) · {FECHA} · Versión {VERSION}",
                    1120, 960, cajas, fl, [("usa", "Usa: una clase recibe o lanza a la otra"), ("composicion", "Composición: contiene"),
                                           ("componente", "Cada clase indica el componente de nivel 3 al que pertenece")],
                    "Tipos y nombres tomados de servicio-ia/app/modelo.py y esquemas.py")


def despliegue() -> Diagrama:
    nube = Caja("nube", 330, 60, 1250, 930, "nodo", "AWS Cloud", punteada=False)
    region = Caja("region", 350, 90, 1210, 880, "nodo", "Región us-east-1 (N. Virginia)", punteada=True)
    ec2 = Caja("ec2", 380, 250, 700, 660, "nodo", "EC2 t3.medium (instancia «randuin»)", ancho_texto=540, lineas=[
        "2 vCPU (burstable) · 4 GiB de RAM (3.832 MiB útiles) · disco EBS gp3 de 30 GB · IP elástica 184.197.32.51",
        "Rol LabInstanceProfile (sin claves de acceso) · Costo ≈ USD 36,42 al mes (30,37 + 2,40 + 3,65)"])
    compose = Caja("compose", 400, 345, 660, 535, "nodo", "Docker Compose (compose.yaml, imágenes :eft de GHCR)", punteada=True, ancho_texto=520, lineas=[
        "Límites de memoria: caddy 96 + gateway 128 + front 64 + dominio 160 + ia 2×192 + postgres 192 + rabbitmq 384 + worker 96 = 1.504 MB",
        "carga-datos (96 MB) corre una vez y termina"])
    C = [420, 650, 880]
    R = [430, 555, 670, 785]
    c = lambda i, x, y, nombre, mem, tipo="contenedor": Caja(i, x, y, 170, 70, tipo, nombre, resp=mem)
    front = c("front", C[0], R[0], "front", "64 MB · 0,25 CPU")
    gateway = c("gateway", C[1], R[0], "gateway", "128 MB · 0,5 CPU")
    caddy = c("caddy", C[2], R[0], "caddy", "96 MB · 0,25 CPU")
    dominio = c("dominio", C[1], R[1], "dominio", "160 MB · 0,5 CPU")
    ia = c("ia", C[2], R[1], "ia ×2 réplicas", "192 MB y 0,5 CPU cada una")
    pg = c("pg", C[0], R[2], "postgres", "192 MB · 0,25 CPU", "bd")
    rabbit = c("rabbit", C[1], R[2], "rabbitmq", "384 MB · 0,5 CPU")
    worker = c("worker", C[2], R[2], "worker", "96 MB · 0,25 CPU")
    carga = c("carga", C[0], R[3], "carga-datos", "96 MB · 0,5 CPU (una vez)")
    apigw = Caja("apigw", 380, 125, 700, 80, "nodo", "Amazon API Gateway · HTTP API «randuin-eft» (9awyywwqng)", lineas=[
        "Entrega HTTPS con certificado de AWS y reenvía todo al Caddy de la EC2 (integración HTTP_PROXY) · ≈ USD 6,00 al mes a 200.000 tx/día"])
    sm = Caja("sm", 1160, 250, 380, 110, "nodo", "Amazon SageMaker · endpoint «randuin-fraude»", lineas=[
        "Serverless · 2.048 MB de memoria · concurrencia máxima 10", "Imagen TensorFlow Serving 2.20 · versión randuin-fraude-20261119-172550",
        "≈ USD 9,72 al mes (cómputo 9,60 + datos 0,12)"])
    s3 = Caja("s3", 1160, 400, 380, 90, "nodo", "Amazon S3 · bucket de EP3", lineas=["Datos de entrenamiento y el modelo (≈ 5 GB)", "≈ USD 0,12 al mes"])
    cw = Caja("cw", 1160, 590, 380, 80, "nodo", "Amazon CloudWatch", lineas=["Métricas Invocations y ModelLatency del endpoint y logs", "≈ USD 1,06 al mes"])
    nav = Caja("nav", 20, 125, 250, 80, "externo", "Navegador y Core de Pagos", resp="Entran por HTTPS (443)")
    gh = Caja("gh", 20, 450, 250, 90, "externo", "GitHub Actions", resp="Pipeline: build, test y deploy por SSH (puerto 22)")
    nv = Caja("nv", 870, 1030, 190, 90, "externo", "API de NVIDIA", resp="Fuera de AWS · nivel gratuito de desarrollo")
    nota = Caja("nota5", 1160, 710, 380, 250, "nota", "Dimensionamiento y costo", lineas=[
        "Memoria: 1.504 MB de límites, y 1.066 MiB usados con 78 peticiones por segundo (28 % de 3.832 MiB): sobra memoria.",
        "CPU: 73 % ocupada y 3 a 5 tareas listas sobre 2 vCPU a 78 peticiones por segundo: el cuello es la CPU, no la memoria.",
        "Endpoint: a 92 por segundo y ~40 ms por invocación hacen falta ~4 simultáneas; la concurrencia 10 deja margen.",
        "Costo con 200.000 tx/día ≈ USD 57 al mes (36,42 + 6,00 + 9,72 + 0,12 + 1,06 + LLM de pago 4,00). Con 1.000.000 tx/día y 2 × t3.xlarge ≈ USD 360."])
    cajas = [nube, region, ec2, compose, apigw, sm, s3, cw, nav, gh, nv, nota, front, gateway, caddy, dominio, ia, pg, rabbit, worker, carga]
    fl = [
        Flecha("f1", "nav", "apigw", "HTTPS :443", [nav.punto("r"), apigw.punto("l", 0.5)]),
        Flecha("f2", "apigw", "caddy", "HTTPS :443", [(caddy.x + 85, apigw.y + apigw.h), caddy.punto("t")], pos=0.2),
        flecha("f3", caddy, gateway, "HTTP\n:8080", "l", 0.5, "r", 0.5),
        flecha("f4", gateway, front, "HTTP\n:80", "l", 0.5, "r", 0.5),
        flecha("f5", gateway, dominio, "HTTP\n:8000", "b", 0.7, "t", 0.7),
        flecha("f6", dominio, gateway, "HTTP\n:8080", "t", 0.3, "b", 0.3),
        flecha("f7", gateway, ia, "HTTP\n:8000", "r", 0.85, "l", 0.5, via=[(850, 490), (850, 590)]),
        flecha("f8", dominio, rabbit, "AMQP :5672", "b", 0.5, "t", 0.5),
        flecha("f9", rabbit, worker, "AMQP\n:5672", "r", 0.5, "l", 0.5),
        flecha("f10", dominio, pg, "SQL :5432", "l", 0.5, "t", 0.5, via=[(505, 590)]),
        flecha("f11", ia, sm, "HTTPS :443,\nboto3", "r", 0.5, "l", 0.7, via=[(1120, 590), (1120, 327)], pos=0.3),
        flecha("f12", worker, nv, "HTTPS :443", "b", 0.5, "t", 0.5, pos=0.55),
        flecha("f13", gh, ec2, "Despliega\npor SSH :22", "r", 0.5, "l", (495 - 250) / 660),
        flecha("f14", carga, pg, "SQL :5432", "t", 0.5, "b", 0.5),
        flecha("f15", sm, s3, "Lee el modelo [S3]", "b", 0.5, "t", 0.5),
    ]
    return Diagrama("Despliegue y dimensionamiento", f"Diagrama de despliegue · Alcance: sistema Randuin en AWS, con dimensionamiento y costo mensual · {FECHA} · Versión {VERSION}",
                    1600, 1140, cajas, fl, [("externo", "Fuera de AWS"), ("contenedor", "Contenedor de Docker Compose"), ("nota", "Nota de dimensionamiento"), ("flecha", "Protocolo y puerto")],
                    "Precios de lista de us-east-1; cálculo en el capítulo 8 del documento")


def main() -> None:
    diagramas = [nivel1(), nivel2(), nivel3(), nivel4(), despliegue()]
    (AQUI / "arquitectura-c4.drawio").write_text(drawio(diagramas), encoding="utf-8", newline="\n")
    (AQUI / "png").mkdir(exist_ok=True)
    nombres = ["01-nivel1-contexto", "02-nivel2-contenedores", "03-nivel3-componentes-ia", "04-nivel4-clases", "05-despliegue-dimensionamiento"]
    import pymupdf
    for d, n in zip(diagramas, nombres):
        s = svg(d)
        (AQUI / "png" / f"{n}.svg").write_text(s, encoding="utf-8", newline="\n")
        doc = pymupdf.open(stream=s.encode("utf-8"), filetype="svg")
        doc[0].get_pixmap(dpi=216).save(AQUI / "png" / f"{n}.png")
        print("listo:", n, f"({d.ancho}x{d.alto})")
    print("drawio:", AQUI / "arquitectura-c4.drawio")


if __name__ == "__main__":
    main()
