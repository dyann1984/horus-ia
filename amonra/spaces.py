"""The workspaces and what each one can really do. Every line names the code that does it, or says it is pending.

state: "ready" works now; "model" works when a language model is available; "pending" does not exist yet.
"""
from __future__ import annotations

READY, MODEL, PENDING = "ready", "model", "pending"

# id: (name, one line, focus given to the model, specialists it may prefer, capabilities)
SPACES = {
    "general": ("Problema abierto", "HORUS decide qué especialistas y herramientas necesita.", "", (), [
        ("Elegir especialistas y calculadoras", READY, "HORUS CORE y ORACLE"),
        ("Resolver vigas, potencia eléctrica y curvas escritas en texto", READY, "PTAH y evaluador numérico"),
        ("Razonar en lenguaje natural sobre cualquier tema", MODEL, "HORUS CORE")]),
    "engineering": ("Ingeniería", "Cálculo con unidades, fórmula, referencias y seis comprobaciones.",
                    "Engineering work: use ptah_calc for every calculation it covers and report the AEGIS gates.",
                    ("ATLAS", "IMHOTEP", "TESLA", "VULCAN"), [
        ("Estructuras, geotecnia, hidráulica, eléctrica y térmica", READY, "PTAH, 27 calculadoras"),
        ("Diagramas de vigas y armaduras", READY, "PTAH"),
        ("Memoria de cálculo en Word", READY, "ANUBIS"),
        ("Leer planos DXF, SVG e IFC adjuntos", READY, "ANUBIS"),
        ("Modelo BIM interactivo y elementos finitos", PENDING, "")]),
    "science": ("Investigación científica", "Preguntas, hipótesis y evidencia sobre tus propias fuentes.",
                "Scientific research: separate evidence, inference and hypothesis; cite attached documents by file and lines; "
                "never cite a paper that was not provided.", ("THOTH",), [
        ("Buscar y citar en los documentos que adjuntes", READY, "THOTH"),
        ("Contrastar valores contradictorios entre fuentes", READY, "THOTH"),
        ("Formular hipótesis y diseñar comprobaciones", MODEL, "HORUS CORE"),
        ("Buscar literatura en internet", PENDING, "")]),
    "math": ("Matemáticas", "Curvas, raíces, extremos e integrales numéricas, con su gráfica.",
             "Mathematics: write formulas in LaTeX, show the derivation, and use math_study for every numerical value.", (), [
        ("Graficar una función y hallar raíces, extremos e integral", READY, "Evaluador numérico"),
        ("Desarrollar demostraciones y derivaciones", MODEL, "HORUS CORE"),
        ("Álgebra simbólica comprobada", PENDING, "")]),
    "finance": ("Finanzas y economía", "Costo de ciclo de vida, comparación de alternativas y precios unitarios.",
                "Economic analysis: use ptah_calc for life-cycle cost, alternatives and unit prices; never invent prices. "
                "This is analysis, not investment advice.", ("MIDAS",), [
        ("Valor presente y costo de ciclo de vida", READY, "MIDAS sobre PTAH"),
        ("Comparar alternativas de inversión", READY, "MIDAS sobre PTAH"),
        ("Precio unitario con materiales, mano de obra e indirectos", READY, "MIDAS sobre PTAH"),
        ("Interpretar estados financieros adjuntos", MODEL, "HORUS CORE y THOTH"),
        ("Datos de mercado en vivo", PENDING, "")]),
    "documents": ("Análisis documental", "Busca, cita y verifica dentro de tus archivos.",
                  "Document analysis: answer only from the attached documents and cite file and lines for every statement.",
                  ("THOTH", "THEMIS"), [
        ("Leer PDF, Word, Excel, DXF, SVG, IFC y texto", READY, "ANUBIS"),
        ("Localizar pasajes y normas con archivo y líneas", READY, "THOTH"),
        ("Resumir y responder preguntas", MODEL, "HORUS CORE"),
        ("Reconocer texto en documentos escaneados", PENDING, "")]),
    "multi": ("Multidisciplinario", "Un problema que cruza disciplinas, repartido entre especialistas.",
              "Multidisciplinary work: split the problem by discipline, solve each part with its tool, then check that the "
              "parts agree on shared quantities.", ("ATLAS", "IMHOTEP", "TESLA", "VULCAN", "MIDAS"), [
        ("Reparto entre especialistas", READY, "HORUS CORE y ORACLE"),
        ("Cálculos de varias disciplinas en una conversación", MODEL, "HORUS CORE y PTAH"),
        ("Especialistas que trabajan en paralelo", PENDING, "")]),
    "evaluation": ("Evaluación de resultados", "Comprueba un valor que ya tienes contra el motor.",
                   "Review work: recompute every reported number with ptah_calc, passing it as a claim, and say which fail.",
                   ("AEGIS",), [
        ("Contrastar un valor declarado con el cálculo", READY, "AEGIS"),
        ("Medir el motor con 455 problemas de solución exacta", READY, "Benchmark Arena"),
        ("Rastrear cada cantidad de una respuesta", READY, "AMUN"),
        ("Revisar un informe completo", MODEL, "HORUS CORE y AEGIS")]),
    "reports": ("Generación de informes", "Convierte una conversación y sus cálculos en un documento.",
                "Report writing: produce a structured report with headings, tables, assumptions and limitations.", ("OSIRIS",), [
        ("Informe en Word de una conversación", READY, "ANUBIS y OSIRIS"),
        ("Libro de Excel con los datos y resultados", READY, "ANUBIS y OSIRIS"),
        ("Redactar el contenido del informe", MODEL, "HORUS CORE"),
        ("Exportar a PDF", PENDING, "")]),
}


def catalog(model_ready: bool) -> list[dict]:
    out = []
    for sid, (name, line, _, prefer, caps) in SPACES.items():
        listed = [{"name": n, "by": by, "state": s, "available": s == READY or (s == MODEL and model_ready)} for n, s, by in caps]
        out.append({"id": sid, "name": name, "summary": line, "specialists": list(prefer), "capabilities": listed})
    return out


def focus(space: str | None) -> str:
    return SPACES[space][2] if space in SPACES else ""
