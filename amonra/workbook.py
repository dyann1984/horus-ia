"""Excel workbooks with the HORUS IA identity. In a unit price every figure is a live formula over the sheet "Datos".

The formulas are evaluated here with the ANUBIS evaluator, so the file also carries their values for readers that do not
recalculate, and so OSIRIS can open the finished file and compare both.
"""
from __future__ import annotations

import io
import os

import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell

from amonra import apu
from amonra.i18n import lang, tr
from anubis import formula as fx

BANNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand", "banner.png")
NAVY, GOLD, BLUE, PALE, LINE, GREY = "#0B1B33", "#C9962E", "#1F4E9E", "#FFF8E5", "#C8CED8", "#5B6575"
MARK = {"MXN": "$", "USD": "$", "COP": "$", "CLP": "$", "ARS": "$", "CAD": "$", "EUR": "€", "GBP": "£", "BRL": "R$", "PEN": "S/"}


def money_format(currency: str) -> str:
    mark = MARK.get(currency, "")
    return (f'"{mark}"' if mark else "") + "#,##0.00"


class Book:
    """Cells are collected first, then evaluated, then written with their values."""

    def __init__(self, currency: str = ""):
        self.cells: dict[str, dict] = {}
        self.setup: dict[str, dict] = {}
        self.charts: list = []
        self.money = money_format(currency)

    def sheet(self, name: str, title: str, widths, subtitle: str = "", landscape: bool = False) -> str:
        name = tr(name)[:31]
        self.cells[name] = {}
        self.setup[name] = {"widths": widths, "landscape": landscape, "checks": [], "area": None}
        self.put(name, 5, 0, title, "title")
        if subtitle:
            self.put(name, 6, 0, subtitle, "note")
        return name

    def put(self, name: str, row: int, col: int, value, style: str = "text") -> str:
        """row counts from 1, col from 0. Text that starts with '=' is a formula only when it comes as Formula."""
        ref = f"{fx.col_letters(col + 1)}{row}"
        self.cells[name][ref] = {"v": None if isinstance(value, Formula) else tr(value), "f": str(value) if isinstance(value, Formula) else None, "s": style, "at": (row - 1, col)}
        return ref

    def line(self, name: str, row: int, values, styles) -> None:
        for col, (v, s) in enumerate(zip(values, [styles] * len(values) if isinstance(styles, str) else styles)):
            if v is not None:
                self.put(name, row, col, v, s)

    def evaluate(self) -> None:
        done: dict = {}

        def value(sheet, ref):
            key = (sheet, ref.replace("$", "").upper())
            if key not in done:
                cell = self.cells[sheet].get(key[1])
                done[key] = None if cell is None else cell["v"] if cell["f"] is None else fx.evaluate(cell["f"], lambda s, r: value(s or sheet, r))
            return done[key]
        for sheet, cells in self.cells.items():
            for ref, cell in cells.items():
                if cell["f"]:
                    cell["v"] = value(sheet, ref)

    def value(self, sheet: str, ref: str):
        return self.cells[sheet][ref]["v"]

    def bytes(self, title: str) -> bytes:
        self.evaluate()
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False, "nan_inf_to_errors": False})
        wb.set_properties({"title": tr(title)[:200], "author": "HORUS IA", "company": "ANURYX SYSTEMS", "comments": tr("Generado y verificado por HORUS IA")})
        wb.set_calc_mode("auto")
        base = {"font_name": "Calibri", "font_size": 11, "valign": "vcenter"}
        edit = {"bg_color": PALE, "font_color": BLUE, "border": 1, "border_color": LINE}
        rule = {"bottom": 1, "bottom_color": LINE}
        total = {"bold": True, "top": 1, "top_color": NAVY}
        grand = {"bold": True, "font_color": "white", "bg_color": NAVY, "font_size": 12}
        m, p, q = {"num_format": self.money}, {"num_format": "0.00%"}, {"num_format": "#,##0.0000"}
        styles = {k: wb.add_format({**base, **v}) for k, v in {
            "text": {**rule, "indent": 1}, "wrap": {**rule, "text_wrap": True, "valign": "top"}, "note": {"italic": True, "font_color": GREY}, "title": {"bold": True, "font_size": 16, "font_color": NAVY},
            "section": {"bold": True, "font_size": 12, "font_color": NAVY, "bottom": 2, "bottom_color": GOLD}, "head": {"indent": 1, "bold": True, "font_color": "white", "bg_color": NAVY, "text_wrap": True, "border": 1, "border_color": NAVY},
            "headr": {"bold": True, "font_color": "white", "bg_color": NAVY, "text_wrap": True, "align": "right", "border": 1, "border_color": NAVY},
            "headp": {"bold": True, "font_color": BLUE, "bg_color": PALE, "align": "right", "border": 1, "border_color": NAVY, "num_format": '+0%;-0%;0%'},
            "money": {**rule, **m}, "pct": {**rule, **p}, "qty": {**rule, **q}, "num": {**rule, "num_format": "#,##0.00"}, "general": rule,
            "imoney": {**edit, **m}, "ipct": {**edit, **p}, "inum": {**edit, "num_format": "#,##0.00##"}, "itext": {**edit, "indent": 1}, "iflag": {**edit, "num_format": "0"},
            "group": {"bold": True, "bg_color": "#EEF1F6", "font_color": NAVY}, "total": total, "totalm": {**total, **m}, "totalp": {**total, **p}, "totalq": {**total, "num_format": "#,##0.00"}, "grand": grand, "grandm": {**grand, **m},
            "grandp": {**grand, **p}, "dmoney": {**rule, "num_format": f"+{self.money};-{self.money};{self.money}"}, "ok": {**rule, "bold": True, "font_color": "#1B6E3C"}}.items()}
        sheets = {n: wb.add_worksheet(n) for n in self.cells}
        for name, cells in self.cells.items():
            ws, conf = sheets[name], self.setup[name]
            for col, w in enumerate(conf["widths"]):
                ws.set_column(col, col, w)
            ws.hide_gridlines(2)
            ws.set_paper(1)
            ws.set_landscape() if conf["landscape"] else ws.set_portrait()
            ws.fit_to_pages(1, 1 if conf["area"] else 0)
            if conf["area"]:
                ws.print_area(0, 0, *conf["area"])
            ws.set_margins(0.5, 0.5, 0.6, 0.7)
            ws.set_footer("&L&9HORUS IA · ANURYX SYSTEMS&C&9&A&R&9" + ("Page &P of &N" if lang() == "en" else "Página &P de &N"))
            ws.insert_image(0, 0, BANNER, {"x_scale": 0.30, "y_scale": 0.30, "description": "HORUS IA, ANURYX SYSTEMS", "object_position": 3})
            ws.set_tab_color(GOLD if name.startswith(tr("Datos")) else NAVY)
            for (r1, c1, r2, c2), rule_ in conf["checks"]:
                ws.data_validation(r1, c1, r2, c2, rule_)
            for cell in cells.values():
                (r, c), fmt, v = cell["at"], styles[cell["s"]], cell["v"]
                if cell["f"]:
                    ws.write_formula(r, c, cell["f"], fmt, "" if v is None else v)
                elif isinstance(v, str):
                    ws.write_string(r, c, v[:32_000], fmt)
                elif v is None:
                    ws.write_blank(r, c, None, fmt)
                else:
                    ws.write_number(r, c, v, fmt)
        for sheet, at, conf in self.charts:
            sheets[sheet].insert_chart(at, bar_chart(wb, **conf), {"object_position": 2})
        wb.close()
        return buf.getvalue()


class Formula(str):
    """Marks a text of ours as a formula. Text of the visitor is never one."""


def bar_chart(wb, title: str, series: list, number: str, size=(760, 330), legend: bool = False, floor=None):
    """Horizontal bars, one colour per series: the length carries the amount and the label its value."""
    chart = wb.add_chart({"type": "bar"})
    for s in series:
        chart.add_series({"name": tr(s["name"]), "categories": s["categories"], "values": s["values"], "fill": {"color": s.get("color", NAVY)}, "border": {"none": True},
                          "gap": 55, "overlap": 100 if len(series) > 1 else 0,
                          **({"data_labels": {"value": True, "num_format": number, "font": {"name": "Calibri", "size": 9, "color": "#333333"}}} if len(series) == 1 else {})})
    chart.set_title({"name": tr(title), "overlay": False, "name_font": {"name": "Calibri", "size": 13, "bold": True, "color": NAVY}})
    chart.set_y_axis({"reverse": True, "num_font": {"name": "Calibri", "size": 10}, "line": {"color": LINE}, "major_tick_mark": "none", "label_position": "low"})
    chart.set_x_axis({**({} if floor is None else {"min": floor}), "num_format": number, "num_font": {"name": "Calibri", "size": 9, "color": GREY}, "major_gridlines": {"visible": True, "line": {"color": "#E6E9EF", "width": 0.75}},
                      "line": {"none": True}, "label_position": "high"})
    chart.set_legend({"position": "bottom", "font": {"name": "Calibri", "size": 10}} if legend else {"none": True})
    chart.set_chartarea({"border": {"none": True}})
    chart.set_size({"width": size[0], "height": size[1]})
    return chart


def add_apu(book: Book, m: dict, study: dict, checks: list, origin, tag: str = "", gates=()) -> dict:
    """The six sheets of a unit price. Returns where each figure is, so the caller can compare it with PTAH."""
    u, cur = m["unit"], m["currency"] or tr("la moneda de la consulta")
    names = {k: f"{tr(k)}{tag}" for k in ("Presupuesto", "Datos", "Matriz APU", "Sensibilidad", "Gráficas", "Verificación")}
    P, D, M, S, G, V = names.values()
    at = lambda sheet, ref: f"'{sheet}'!{ref}"
    F = Formula

    book.sheet(P, "Presupuesto", [44, 20, 22, 16, 4, 4], f"Importes en {cur}. Todo se recalcula al cambiar la hoja {D}.")
    # ------------------------------------------------ Datos
    book.sheet(D, "Datos del análisis", [44, 16, 25, 16, 18, 48], "Cambia solo las celdas de color crema: el libro completo se recalcula.", landscape=True)
    row = 8
    book.line(D, row, ["Parámetros", None, None, None, None, None], "section")
    book.line(D, row + 1, ["Concepto", "Valor", "Unidad", "", "", "Origen"], ["head", "headr", "head", "head", "head", "head"])
    said = "Dato de la consulta"
    params = [("quantity", "Cantidad de obra", m["quantity"] or 1, "inum", u, said if m["quantity"] else "No indicada: escribe la cantidad de obra"),
              ("yield", "Rendimiento de la cuadrilla", m["yield"], "inum", f"{u}/{apu.PERIODS[m['per']]}", origin("productivity")),
              ("wage", "Factor de salario real (FSR)", m["wage_factor"], "inum", "factor",
               said if m["wage_given"] else "No indicado: 1.00 deja los salarios como los diste"),
              ("tools", "Herramienta menor", m["tools"], "ipct", "de la mano de obra", origin("minor_tools_pct")),
              ("indirect", "Indirectos", m["indirect_pct"], "ipct", "del costo directo", origin("indirect_pct")),
              ("financing", "Financiamiento", m["financing_pct"], "ipct", "de directo + indirectos", origin("financing_pct")),
              ("profit", "Utilidad", m["profit_pct"], "ipct", "del acumulado", origin("profit_pct")),
              ("vat", "IVA", m["vat"], "ipct", "del subtotal",
               said if m["vat_given"] else "No indicado: escribe la tasa que aplique"),
              ("round", "Redondear el precio unitario a centavos", 0, "iflag", "1 = sí, 0 = no", "Con 0 se conserva el valor exacto de PTAH")]
    mixed = any(r["per"] != m["per"] for k in ("labor", "equipment") for r in m[k])
    if mixed:
        params.insert(2, ("hours", "Horas por jornada", m["hours"], "inum", "h", said if m["hours_given"] else "Supuesto"))
    ref = {}
    for n, (key, label, value, style, unit, source) in enumerate(params, row + 2):
        book.line(D, n, [label, value, unit, "", "", source], ["text", style, "text", "text", "text", "text"])
        ref[key] = at(D, f"$B${n}")
        rule = {"validate": "list", "source": [0, 1]} if key == "round" else {"validate": "decimal", "criteria": ">" if key in ("yield", "quantity", "wage", "hours") else ">=", "value": 0,
                "error_title": tr("Dato no válido"), "error_message": tr("Escribe un número " + ("mayor que cero." if key in ("yield", "quantity", "wage", "hours") else "de cero en adelante."))}
        book.setup[D]["checks"].append(((n - 1, 1, n - 1, 1), rule))
    row += len(params) + 3
    where: dict[str, list] = {}
    for key, title, heads in (("materials", "Materiales por unidad de obra", ["Concepto", "Unidad", f"Cantidad por {u}", "Desperdicio", "Precio unitario", "Origen"]),
                              ("labor", "Mano de obra", ["Categoría", "Periodo", "Personas", "FSR", "Salario base", "Origen"]),
                              ("equipment", "Equipo", ["Equipo", "Periodo", "Cantidad", "", "Tarifa", "Origen"])):
        if not m[key]:
            continue
        book.line(D, row, [title, None, None, None, None, None], "section")
        book.line(D, row + 1, heads, ["head", "head", "headr", "headr", "headr", "head"])
        where[key] = []
        for n, r in enumerate(m[key], row + 2):
            fourth, style = (r["waste"], "ipct") if key == "materials" else (F(f"={ref['wage'].split('!')[1]}"), "inum") if key == "labor" else ("", "text")
            book.line(D, n, [r["name"], r["unit"], r["quantity"], fourth, r["price"], origin(r["name"])], ["itext", "itext", "inum", style, "imoney", "text"])
            where[key].append(n)
        row = n + 2
    # ------------------------------------------------ Matriz
    book.sheet(M, "Matriz de análisis de precio unitario", [44, 14, 18, 18, 18, 14], f"Por {u}. Importes en {cur}.", landscape=True)
    book.line(M, 8, ["Concepto", "Unidad", f"Cantidad por {u}", "Precio", "Importe", "% del directo"], ["head", "head", "headr", "headr", "headr", "headr"])
    pace = {p: (ref["yield"] if p == m["per"] else f"({ref['yield']}*{ref['hours']})" if p == "day" else f"({ref['yield']}/{ref['hours']})") for p in ("day", "hour") if p == m["per"] or mixed}
    n, sub, lines = 9, {}, []
    for key, title in apu.GROUPS:
        if key == "minor_tools":
            if not m["labor"]:
                continue
            book.line(M, n, [title, "", "", "", "", ""], "group")
            book.line(M, n + 1, ["Herramienta menor", "%", F(f"={ref['tools']}"), F(f"={sub['labor']}"), F(f"=C{n + 1}*D{n + 1}")], ["text", "text", "pct", "money", "money"])
            rows = [n + 1]
        else:
            if key not in where:
                continue
            book.line(M, n, [title, "", "", "", "", ""], "group")
            rows = []
            for k, (r, d) in enumerate(zip(m[key], where[key]), n + 1):
                c = lambda col: at(D, f"{col}{d}")
                qty = f"={c('C')}*(1+{c('D')})" if key == "materials" else f"={c('C')}/{pace[r['per']]}"
                cost = f"={c('E')}*{c('D')}" if key == "labor" else f"={c('E')}"
                book.line(M, k, [F(f"={c('A')}"), F(f"={c('B')}"), F(qty), F(cost), F(f"=C{k}*D{k}")], ["text", "text", "qty", "money", "money"])
                rows.append(k)
        lines += rows
        n = rows[-1] + 1
        book.line(M, n, [f"Subtotal {title.lower()}", "", "", "", F(f"=SUM(E{rows[0]}:E{rows[-1]})")], ["total", "total", "total", "total", "totalm"])
        sub[key] = f"E{n}"
        n += 1
    direct = n
    book.line(M, n, ["COSTO DIRECTO", "", "", "", F("=" + "+".join(sub.values())), F(f"=IF(E{n}=0,0,1)")], ["total", "total", "total", "total", "totalm", "totalp"])
    for r in [*lines, *[int(x[1:]) for x in sub.values()]]:
        book.put(M, r, 5, F(f"=IF($E${direct}=0,0,E{r}/$E${direct})"), "pct" if r in lines else "totalp")
    base, close = f"E{direct}", {}
    for key, title in (("indirect", "Indirectos"), ("financing", "Financiamiento"), ("profit", "Utilidad")):
        n += 1
        book.line(M, n, [title, "%", F(f"={ref[key]}"), F(f"={base}"), F(f"=C{n}*D{n}"), F(f"=IF($E${direct}=0,0,E{n}/$E${direct})")], ["text", "text", "pct", "money", "money", "pct"])
        close[key] = f"E{n}"
        base += f"+E{n}"
    n += 1
    unit_price = f"E{n}"
    book.line(M, n, [f"PRECIO UNITARIO POR {u}, SIN IVA", "", "", "", F(f"={base}"), F(f"=IF($E${direct}=0,0,E{n}/$E${direct})")], ["grand", "grand", "grand", "grand", "grandm", "grandp"])
    book.put(M, n + 2, 0, "Se muestran dos decimales; los cálculos usan el valor completo.", "note")
    # ------------------------------------------------ Presupuesto
    book.line(P, 8, ["Resultado", "", "", ""], "section")
    book.line(P, 9, [f"Precio unitario por {u}, sin IVA", F(f"=IF({ref['round']}=1,ROUND({at(M, unit_price)},2),{at(M, unit_price)})")], ["total", "totalm"])
    book.line(P, 10, ["Cantidad de obra", F(f"={ref['quantity']}"), u], ["text", "num", "text"])
    book.line(P, 11, ["Duración estimada con una cuadrilla", F(f"={ref['quantity']}/{ref['yield']}"), "jornadas" if m["per"] == "day" else "horas"], ["text", "num", "text"])
    book.line(P, 13, ["Presupuesto por rubro", f"Por {u}", "Total de la obra", "% del total"], ["head", "headr", "headr", "headr"])
    n = 14
    first = n
    for title, cell in [*((t, sub[k]) for k, t in apu.GROUPS if k in sub), *((t, close[k]) for k, t in apu.CLOSING)]:
        book.line(P, n, [title, F(f"={at(M, cell)}"), F(f"=B{n}*$B$10"), F(f"=IF({at(M, unit_price)}=0,0,B{n}/{at(M, unit_price)})")], ["text", "money", "money", "pct"])
        n += 1
    last = n - 1
    book.line(P, n, ["Subtotal sin IVA", F("=B9"), F("=ROUND(B9*B10,2)"), F(f"=SUM(D{first}:D{last})")], ["total", "totalm", "totalm", "totalp"])
    book.line(P, n + 1, ["IVA", F(f"={ref['vat']}"), F(f"=ROUND(C{n}*B{n + 1},2)"), ""], ["text", "pct", "money", "text"])
    book.line(P, n + 2, [F(f'=IF({ref["vat"]}=0,"{tr("PRESUPUESTO TOTAL SIN IVA (tasa no indicada o cero)")}","{tr("PRESUPUESTO TOTAL CON IVA")}")'), "", F(f"=C{n}+C{n + 1}"), ""], ["grand", "grand", "grandm", "grand"])
    out = {"sheets": {k: v for k, v in names.items()}, "direct": (M, f"E{direct}"), "unit_price": (M, unit_price), "subtotal": (P, f"C{n}"), "vat": (P, f"C{n + 1}"), "total": (P, f"C{n + 2}"), "rubros": (first, last), "ref": ref, "rows": where}
    book.put(P, n + 3, 0, "Los rubros se muestran a centavos y el subtotal se redondea una sola vez, por eso su suma puede diferir en un centavo.", "note")
    n += 5
    if where.get("materials"):
        book.line(P, n, ["Materiales para toda la obra", "Unidad", "Cantidad con desperdicio", "Importe"], ["head", "head", "headr", "headr"])
        for k, r in enumerate([x for x in lines][:len(where["materials"])], n + 1):
            book.line(P, k, [F(f"={at(M, f'A{r}')}"), F(f"={at(M, f'B{r}')}"), F(f"={at(M, f'C{r}')}*$B$10"), F(f"={at(M, f'E{r}')}*$B$10")], ["text", "text", "num", "money"])
    # ------------------------------------------------ Sensibilidad
    book.sheet(S, "Sensibilidad de precios", [44, 18, 18, 18, 18, 18], "Cada fila mueve un solo dato y deja fijos los demás. Las variaciones de color crema se pueden cambiar.", landscape=True)
    moves = [r for r in study["sensitivity"]]
    mat = lines[:len(where.get("materials", []))]
    crew = "+".join(at(M, sub[k]) for k in ("labor", "minor_tools", "equipment") if k in sub)
    effect = {"labor": "+".join(at(M, sub[k]) for k in ("labor", "minor_tools") if k in sub), "equipment": at(M, sub["equipment"]) if "equipment" in sub else "0"}
    cd, pu, seen = at(M, f"$E${direct}"), at(M, f"${unit_price[0]}${unit_price[1:]}"), 0
    book.line(S, 8, [f"Precio unitario por {u}, sin IVA", "Importe actual", *study["steps"]], ["head", "headr", *["headp"] * 4])
    second = 8 + len(moves) + 3
    book.line(S, second, ["Cambio en el presupuesto sin IVA", "Subtotal actual", *[F(f"={c}$8") for c in "CDEF"]], ["head", "headr", *["headp"] * 4])
    for k, r in enumerate(moves):
        a, b = 9 + k, second + 1 + k
        if r["kind"] == "material":
            line = mat[seen]
            seen += 1
            label, amount = F(f"={at(M, f'A{line}')}"), at(M, f"E{line}")
        else:
            label, amount = {"labor": "Salarios (con herramienta menor)", "equipment": "Equipo", "yield": "Rendimiento de la cuadrilla"}[r["kind"]], crew if r["kind"] == "yield" else effect[r["kind"]]
        book.line(S, a, [label, F(f"={amount}")], ["text", "money"])
        book.line(S, b, [F(f"=A{a}"), F(f"={at(P, out['subtotal'][1])}")], ["text", "money"])
        for c in "CDEF":
            change = f"$B{a}*(1/(1+{c}$8)-1)" if r["kind"] == "yield" else f"$B{a}*{c}$8"
            book.put(S, a, ord(c) - 65, F(f"=IF({cd}=0,0,({cd}+{change})*{pu}/{cd})"), "money")
            book.put(S, b, ord(c) - 65, F(f"=({c}{a}-{pu})*{ref['quantity']}"), "dmoney")
    book.put(S, second + len(moves) + 2, 0, "Un rendimiento mayor baja el precio: la misma cuadrilla cuesta menos por unidad.", "note")
    out["sensitivity"] = [[(S, f"{c}{9 + k}") for c in "CDEF"] for k in range(len(moves))]
    # ------------------------------------------------ Gráficas
    book.sheet(G, "Gráficas", [14] * 9, "Se actualizan con la hoja " + D + ".")
    cat = lambda s, c, a, b: f"='{s}'!${c}${a}:${c}${b}"
    n_ = book.money.replace(".00", "")
    book.charts.append((G, "A8", {"title": f"En qué se va el presupuesto ({cur}, sin IVA)", "number": n_, "series": [{"name": "Importe", "categories": cat(P, "A", first, last), "values": cat(P, "C", first, last)}]}))
    # each concept with its share: a helper list, because the matrix has subtotals between its rows
    book.line(G, 60, ["Concepto", "", "", f"Importe por {u}"], ["head", "head", "head", "headr"])
    for k, r in enumerate(lines, 61):
        book.line(G, k, [F(f"={at(M, f'A{r}')}"), "", "", F(f"={at(M, f'E{r}')}")], ["text", "text", "text", "money"])
    book.charts.append((G, "A26", {"title": f"Costo directo por concepto, por {u}", "number": book.money, "series": [{"name": "Importe", "categories": cat(G, "A", 61, 60 + len(lines)), "values": cat(G, "D", 61, 60 + len(lines)), "color": GOLD}]}))
    book.charts.append((S, f"A{second + len(moves) + 4}", {"title": "Cambio en el presupuesto si cada dato se mueve", "number": n_, "legend": True, "size": (900, 360), "series": [
        {"name": cat(S, "D", second, second).split(":")[0], "categories": cat(S, "A", second + 1, second + len(moves)), "values": cat(S, "D", second + 1, second + len(moves)), "color": "#7D8CA3"},
        {"name": cat(S, "E", second, second).split(":")[0], "categories": cat(S, "A", second + 1, second + len(moves)), "values": cat(S, "E", second + 1, second + len(moves)), "color": GOLD}]}))
    book.setup[G]["area"] = (43, 8)
    book.setup[S]["area"] = (second + len(moves) + 24, 5)
    # ------------------------------------------------ Verificación
    book.sheet(V, "Verificación", [44, 22, 22, 18, 22], "Compara el libro con el cálculo original de PTAH. Si cambias los datos, la diferencia aparece aquí.", landscape=True)
    book.line(V, 8, ["Resultado", "Libro", "PTAH", "Diferencia", "Estado"], ["head", "headr", "headr", "headr", "head"])
    q = m["quantity"] or 1
    for n, (label, key, value) in enumerate((("Costo directo", "direct", m["cost"]["direct"]), ("Precio unitario sin IVA", "unit_price", m["cost"]["unit_price_before_tax"]),
                                             ("Presupuesto sin IVA", "subtotal", round(m["cost"]["unit_price_before_tax"] * q + 1e-9, 2))), 9):
        book.line(V, n, [label, F(f"={at(*out[key])}"), value, F(f"=B{n}-C{n}"), F(f'=IF(ABS(D{n})<0.005,"{tr("Coincide")}","{tr("Datos modificados")}")')], ["text", "money", "money", "dmoney", "ok"])
    n = 13
    if checks:
        book.line(V, n, ["Integridad del documento", "Módulo", "Resultado", "", ""], "head")
        for n, c in enumerate(checks, n + 1):
            book.line(V, n, [c["check"], c["by"], c["status"], c["detail"]], ["text", "text", "ok", "text"])
        n += 2
    book.line(V, n, ["Revisión del cálculo por AEGIS", "Estado"], "head")
    for n, (gate, status) in enumerate(gates, n + 1):
        book.line(V, n, [gate, status], "text")
    book.put(V, n + 2, 0, "Comprobación automática: no sustituye la revisión ni la firma de un profesional responsable.", "note")
    return out
