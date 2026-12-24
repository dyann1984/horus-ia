"""The twelve areas of work and what each one does today. "ready" works now, "model" needs a language model, "pending" does not exist."""
from __future__ import annotations

R, M, P = "ready", "model", "pending"
# id: (name, one line, agent, calculators, [(capability, state, what does it)])
AREAS = {
    "civil": ("Ingeniería civil", "Suelo, cimentación, hidráulica y movimiento de tierras.", "IMHOTEP", ("bearing_capacity", "elastic_settlement", "consolidation_settlement", "manning", "hazen_williams", "material_quantities"), [
        ("Zapata corrida por capacidad admisible", R, "Proyecto"), ("Capacidad de carga y asentamientos", R, "Calculadoras"), ("Canales y tuberías", R, "Calculadoras"), ("Topografía y movimiento de tierras en 3D", P, "")]),
    "arquitectura": ("Arquitectura", "Planta, locales, vanos y medidas mínimas.", "DAEDALUS", (), [
        ("Planta de vivienda de uno o dos niveles", R, "Proyecto"), ("Revisión de medidas mínimas", R, "Proyecto"), ("Planta para CAD en DXF", R, "Proyecto"), ("Fachadas y cortes", R, "Proyecto"), ("Imagen realista", P, ""), ("Otros usos: oficina, bodega o comercio", P, "")]),
    "estructural": ("Ingeniería estructural", "Vigas, armaduras, secciones y losas.", "ATLAS", ("beam", "truss2d", "equilibrium", "section_properties", "member_stress"), [
        ("Losa maciza o de vigueta y bovedilla", R, "Proyecto"), ("Vigas y armaduras con sus diagramas", R, "Calculadoras"), ("Análisis sísmico y de viento", P, ""), ("Marcos en 3D y elementos finitos", P, "")]),
    "construccion": ("Construcción", "Cantidades, rendimientos y cuadrillas.", "IMHOTEP", ("material_quantities",), [
        ("Cuantificación de la vivienda", R, "Proyecto"), ("Generadores de obra por muro, vano y local", R, "Proyecto"), ("Explosión de insumos", R, "Proyecto"), ("Registro del avance de obra", R, "Proyecto"), ("Bitácora con fotografías", P, "")]),
    "electrica": ("Ingeniería eléctrica", "Cargas, alimentadores y balance.", "TESLA", ("ac_power", "voltage_drop", "dc_network", "load_balance", "cable_capacity"), [
        ("Carga demandada y alimentador de la vivienda", R, "Proyecto"), ("Potencia, caída de tensión y ampacidad", R, "Calculadoras"), ("Diagrama unifilar", R, "Proyecto"), ("Reparto entre fases y puesta a tierra", P, "")]),
    "mecanica": ("Ingeniería mecánica", "Fluidos, calor, gases y aire.", "VULCAN", ("ideal_gas", "sensible_heat", "carnot_limits", "pipe_flow", "heat_conduction", "heat_exchanger", "psychrometrics", "air_process"), [
        ("Transmitancia de los muros", R, "Proyecto"), ("Tuberías, intercambiadores y aire húmedo", R, "Calculadoras"), ("Selección de equipos comerciales", P, "")]),
    "instalaciones": ("Instalaciones", "Agua, drenaje y electricidad del edificio.", "IMHOTEP", ("hazen_williams", "manning", "voltage_drop"), [
        ("Consumo de agua, bombeo y drenaje principal", R, "Proyecto"), ("Conteo de salidas y muebles", R, "Proyecto"), ("Isométricos de instalaciones", P, ""), ("Gas", P, "")]),
    "costos": ("Costos y presupuestos", "Precios unitarios, matrices y comparación.", "MIDAS", ("apu_matrix", "lifecycle_cost", "compare_alternatives"), [
        ("Presupuesto con matrices y fuentes de precio", R, "Proyecto"), ("Libro de Excel con fórmulas", R, "Proyecto"), ("Precio unitario de cualquier concepto", R, "Calculadoras"), ("Precios de proveedores en vivo", P, "")]),
    "planeacion": ("Planeación de obra", "Programa, ruta crítica y cuadrillas.", "HORUS CORE", (), [
        ("Programa por ruta crítica", R, "Proyecto"), ("Efecto de sumar cuadrillas", R, "Scenario Lab"), ("Avance ponderado por costo", R, "Proyecto"), ("Flujo de efectivo", R, "Proyecto"), ("Anticipos y plazos de pago", P, "")]),
    "calidad": ("Control de calidad", "Comprobación independiente de cada resultado.", "AEGIS", (), [
        ("Seis puertas por cálculo", R, "AEGIS"), ("Segunda ruta para costo, plazo y volumen", R, "Proyecto"), ("Contraste de un valor declarado", R, "Consultas"), ("Listas de inspección en obra", P, "")]),
    "riesgos": ("Análisis de riesgos", "Alertas técnicas, supuestos e incompatibilidades.", "THEMIS", (), [
        ("Matriz de riesgos con costo y días recalculados", R, "Proyecto"), ("Alertas por suelo, claros, terreno y presupuesto", R, "Proyecto"), ("Supuestos y precios sin fuente", R, "Proyecto"), ("Análisis de un riesgo descrito en texto", M, "HORUS CORE"), ("Simulación probabilística", P, "")]),
    "documentacion": ("Documentación técnica", "Memorias, expedientes y búsqueda en tus archivos.", "ANUBIS", (), [
        ("PDF, Word, Excel, CSV, SVG, DXF y JSON", R, "Proyecto"), ("Leer y citar PDF, Word, Excel, DXF e IFC", R, "THOTH"), ("Redactar textos técnicos", M, "HORUS CORE"), ("Reconocer documentos escaneados", P, "")]),
}


def catalog(model_ready: bool, titles: dict) -> list:
    return [{"id": k, "name": n, "summary": text, "agent": agent, "calculators": [{"id": c, "title": titles[c][0]} for c in calcs],
             "capabilities": [{"name": c, "by": by, "state": st, "available": st == R or (st == M and model_ready)} for c, st, by in caps]} for k, (n, text, agent, calcs, caps) in AREAS.items()]
