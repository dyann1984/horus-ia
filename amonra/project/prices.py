"""Starting prices. Each one says where it comes from: a published range with its date, or an assumption without a source.

They are not quotations. The visitor replaces any of them and the project is calculated again.
"""
from __future__ import annotations

PUBLISHED, ASSUMED, GIVEN = "publicado", "supuesto", "tuyo"
CM = ("Cuántos Materiales, precios de referencia México 2026", "https://cuantosmateriales.com/precios/", "2026-10-11")
OE = ("OneEstimate, lista de precios de materiales 2026", "https://oneestimate.ai/en/blog/lista-precios-materiales-construccion-mexico-2026", "2026-08-22")
QT = ("Quotara, precios de autoservicio revisados en octubre de 2026", "https://quotara.site/blog/costo-materiales-construccion-mexico-2026", "2026-10-31")
TC = ("Tanda Casa, vigueta y bovedilla 2026", "https://tandacasa.com/blog/vigueta-y-bovedilla-precio-m2-2026", "2026")
BJ = ("Catálogo de materiales BAJLUM", "https://irp.cdn-website.com/b2f579ff/files/uploaded/CATALOGO_MATERIALES_BAJLUM+%281%29.pdf", "sin fecha")
NO = ("Valor de partida de HORUS sin fuente publicada: cotízalo", "", "")

# key: (name, unit, price, low, high, source). A published price is the middle of its published range.
CATALOG = {
    "cemento": ("Cemento gris CPC 30R", "bulto 50 kg", 257.0, 215, 299, CM),
    "cal": ("Cal hidratada", "bulto 25 kg", 105.0, 95, 115, CM),
    "arena": ("Arena de mina o río", "m3", 650.0, 580, 720, CM),
    "grava": ('Grava de 3/4"', "m3", 720.0, 650, 790, CM),
    "block": ("Block de concreto 15×20×40", "pieza", 20.0, 18, 22, CM),
    "tabique": ("Tabique rojo recocido 7×14×28", "pieza", 6.0, 5, 7, CM),
    "varilla": ("Varilla corrugada grado 42", "kg", 25.65, 24.5, 26.8, OE),
    "alambre": ("Alambre recocido calibre 18", "kg", 45.0, 35, 55, CM),
    "malla": ("Malla electrosoldada 6×6-10/10", "m2", 65.0, 58, 72, OE),
    "armex": ("Armadura prefabricada 15×15-4", "tramo 6 m", 302.5, 285, 320, OE),
    "vigueta": ("Vigueta pretensada", "m", 122.5, 95, 150, TC),
    "bovedilla": ("Bovedilla de poliestireno 60×123×15", "pieza", 125.0, 125, 125, BJ),
    "loseta_basica": ("Loseta cerámica 40×40", "m2", 170.0, 120, 220, CM),
    "loseta_media": ("Loseta 60×60", "m2", 280.0, 180, 380, CM),
    "adhesivo": ("Adhesivo para loseta", "saco 20 kg", 180.0, 140, 220, CM),
    "boquilla": ("Boquilla", "saco 5 kg", 100.0, 70, 130, CM),
    "pintura": ("Pintura vinílica", "cubeta 19 L", 1900.0, 1200, 2600, CM),
    "impermeabilizante": ("Impermeabilizante 7 años", "cubeta 19 L", 1500.0, 1100, 1900, CM),
    "tinaco": ("Tinaco de 1,100 L", "pieza", 3100.0, 2400, 3800, CM),
    "cable12": ("Cable THW-LS calibre 12", "m", 14.39, 14.39, 14.39, QT),
    "pvc4": ("Tubo PVC sanitario 4 pulgadas", "m", 61.67, 61.67, 69.17, QT),
    "cimbra": ("Madera de cimbra, por uso", "m2", 95.0, None, None, NO),
    "puntal": ("Puntales y apuntalamiento, por uso", "m2", 38.0, None, None, NO),
    "agua": ("Agua para obra", "m3", 130.0, None, None, NO),
    "material_electrico": ("Caja, tubería, apagador o contacto", "salida", 165.0, None, None, NO),
    "tablero": ("Centro de carga, interruptores y tierra", "juego", 3900.0, None, None, NO),
    "cable_alimentador": ("Cable del alimentador, por conductor", "m", 62.0, None, None, NO),
    "material_hidraulico": ("Tubería y conexiones de agua", "salida", 420.0, None, None, NO),
    "registro": ("Registro sanitario", "pieza", 850.0, None, None, NO),
    "cisterna": ("Cisterna prefabricada 2,800 L con bomba", "pieza", 11800.0, None, None, NO),
    "calentador": ("Calentador de gas", "pieza", 4600.0, None, None, NO),
    "bano_basico": ("Muebles y llaves de un baño, básicos", "juego", 4800.0, None, None, NO),
    "bano_medio": ("Muebles y llaves de un baño, medios", "juego", 9200.0, None, None, NO),
    "cocina": ("Tarja, mezcladora y cubierta", "juego", 7500.0, None, None, NO),
    "ventana_basica": ("Ventana de aluminio y vidrio 3 mm", "m2", 1850.0, None, None, NO),
    "ventana_media": ("Ventana de aluminio y vidrio 6 mm", "m2", 2700.0, None, None, NO),
    "puerta": ("Puerta de tambor con marco y chapa", "pieza", 2650.0, None, None, NO),
    "puerta_principal": ("Puerta metálica principal", "pieza", 6200.0, None, None, NO),
    "aislante": ("Panel de poliestireno 2.5 cm", "m2", 68.0, None, None, NO),
    "jornal_oficial": ("Oficial, salario base por jornada", "jornada", 600.0, None, None, NO),
    "jornal_ayudante": ("Ayudante, salario base por jornada", "jornada", 430.0, None, None, NO),
    "campo_semana": ("Residencia, almacén y gastos de campo", "semana", 5200.0, None, None, NO),
}
# Official figures the results are compared with. They are references, not prices of the budget.
LEGAL = {
    "oficial_2027": (401.60, "CONASAMI, salario mínimo profesional de oficial de albañilería, vigente desde el 1 de enero de 2027",
                     "https://www.unotv.com/nacional/conasami-publica-tabla-de-salarios-minimos-de-oficios-profesiones-y-trabajos-especiales-para-2027/"),
    "general_2027": (348.12, "CONASAMI, salario mínimo general 2027", "https://www.publimetro.com.mx/noticias/2026/12/08/salarios-profesionales-2027-cuanto-sube-oficio-cuanto-deben-pagarte/"),
    "imss_social": (1283.0, "IMSS, costo de mano de obra por m² de casa habitación de interés social (DOF, 6 de febrero de 2026)",
                    "https://www.imss.gob.mx/sites/all/statics/pdf/otros/2026_02_06_MAT_imss-ACDO.AS2.HCT.270126_9.P.DIR.pdf"),
    "imss_medio": (1523.0, "IMSS, costo de mano de obra por m² de casa habitación tipo medio (DOF, 6 de febrero de 2026)",
                   "https://www.imss.gob.mx/sites/all/statics/pdf/otros/2026_02_06_MAT_imss-ACDO.AS2.HCT.270126_9.P.DIR.pdf"),
    "m2_economica": ((8000.0, 13000.0), "InformaBTL, costo medio por m² de vivienda económica en México, julio de 2026",
                     "https://www.informabtl.com/cuanto-cuesta-construir-una-casa-barata-de-100-metros-cuadrados/"),
}


def table(own: dict | None = None) -> dict:
    """{key: {name, unit, price, basis, source, url, date, low, high}} with the visitor's prices on top."""
    out = {}
    for k, (name, unit, price, low, high, (source, url, date)) in CATALOG.items():
        mine = (own or {}).get(k)
        out[k] = {"name": name, "unit": unit, "price": price if mine is None else float(mine), "low": low, "high": high,
                  "basis": GIVEN if mine is not None else PUBLISHED if url else ASSUMED,
                  "source": "Precio que escribiste" if mine is not None else source, "url": "" if mine is not None else url, "date": "" if mine is not None else date}
    return out
