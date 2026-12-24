"""Regression of the first live answers with a model: 40 elements where the engine used 160, a thermal standard cited for a gravity load,
and a beam declared safe without section or material."""
import json
import re
import unittest
import unittest.mock

try:
    from test_amonra import SID, Base, call, chunk, sse
except ImportError:
    raise unittest.SkipTest("requirements-api.txt is not installed") from None
from amonra import chat, claims, engine, i18n, section

BEAM = {"L": "6 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}], "loads": [{"type": "udl", "w": "12 kN/m"}]}
ASK = "Viga simple de 6 m con carga uniforme de 12 kN/m. Dame el momento máximo y dime si resiste."
SECTION = {"section": {"shape": "rectangle", "b": "0.2 m", "h": "0.4 m"}, "M": "54 kN*m", "allowable_sigma": "12 MPa"}
# the shape of the reply that the owner received
LIVE = """El momento máximo es **54 kN·m** en el centro del vano.

**Método:** elementos finitos de Euler-Bernoulli con 40 elementos.

La viga resiste la carga aplicada. No se puede certificar un reglamento sin la sección y el material.

**Referencias**
- EN 1991-1-5 para las acciones sobre la estructura
- Timoshenko y Gere, Mechanics of Materials"""


def cards(*wanted):
    out = []
    for calc, inputs in wanted:
        out.append({**engine.calculate(calc, inputs), "request": {"calc": calc, "inputs": inputs}})
    return out


class Claims(unittest.TestCase):
    def setUp(self):
        self.beam = cards(("beam", BEAM))

    def kinds(self, text, what=None, given=ASK, sources=()):
        return [f["kind"] for f in claims.review(text, self.beam if what is None else what, given, sources)[1]]

    def test_the_live_reply_is_put_right(self):
        text, found = claims.review(LIVE, self.beam, ASK)
        self.assertEqual(sorted(f["kind"] for f in found), ["method", "norm", "strength"])
        self.assertIn("160 elementos", text)
        self.assertIn("54 kN·m", text)
        self.assertIn("No se puede certificar", text)
        self.assertIn("Timoshenko", text)
        for gone in ("40 elementos", "1991", "resiste la carga"):
            self.assertNotIn(gone, text)

    def test_a_heading_left_without_content_goes_too(self):
        self.assertEqual(claims.review("M = 54 kN·m.\n\n### Normas\n- EN 1991-1-5", self.beam, ASK)[0], "M = 54 kN·m.")

    def test_method_data_are_the_engines(self):
        for text in ("Se usaron 40 elementos finitos.", "The model has 40 elements.", "| Número de elementos | 40 |", "La malla tiene 41 nodos."):
            with self.subTest(text):
                fixed, found = claims.review(text, self.beam, ASK)
                self.assertEqual([f["kind"] for f in found], ["method"])
                self.assertRegex(fixed, r"16[01]")
        self.assertEqual(self.kinds("Se usaron 160 elementos y 161 nodos."), [])
        self.assertEqual(self.kinds("Convergió en 12 iteraciones."), ["method"])

    def test_only_returned_or_given_standards(self):
        for text in ("Según EN 1991-1-5.", "Conforme a UNE-EN 1993-1-1.", "See ACI 318-19.", "Según el Eurocódigo 3.", "Según las NTC de concreto.", "AISC 360-22 aplica."):
            self.assertEqual(self.kinds(text), ["norm"], text)
        self.assertEqual(self.kinds("Revisa con ACI 318-19.", given="Diseña con ACI 318-19"), [])
        drop = cards(("voltage_drop", engine.EXAMPLES["voltage_drop"]))
        for text in ("Fórmula de IEC 60364-5-52.", "Serie IEC 60364.", "IEEE Std 141."):
            self.assertEqual(self.kinds(text, drop), [], text)
        self.assertEqual(self.kinds("Según IEC 60364-7-701.", drop), ["norm"])

    def test_every_reference_of_the_engine_can_be_cited(self):
        for calc, inputs in engine.EXAMPLES.items():
            card = cards((calc, inputs))
            for ref in card[0]["result"]["references"]:
                self.assertNotIn("norm", self.kinds(f"Referencia: {ref}", card), ref)

    def test_strength_needs_a_checked_limit(self):
        for text in ("La viga resiste.", "La viga es segura.", "La sección es adecuada para la carga.", "El diseño cumple.", "The beam is safe.", "It can safely carry the load.",
                     "The beam complies with the code.", "La viga no necesita refuerzo.", "La viga no resiste."):
            self.assertEqual(self.kinds(text), ["strength"], text)
        for text in ("No se puede afirmar que la viga resiste.", "Para saber si resiste faltan la sección y el material.", "Strength was not checked.", "¿Cumple la viga?",
                     "La solución satisface el equilibrio.", "Whether it is safe depends on the section."):
            self.assertEqual(self.kinds(text), [], text)

    def test_a_list_of_missing_data_stays(self):
        for text in ("Falta:\n\n1. Sección transversal.\n2. Material (resistencia o esfuerzo admisible).", "I need:\n- Material resistance and allowable stress\n- Flexural resistance of the section"):
            self.assertEqual(claims.review(text, self.beam, ASK), (text, []))
        for text in ("Las vigas resisten.", "Las piezas no resisten.", "It resists the load.", "The beams withstand it."):
            self.assertEqual(self.kinds(text), ["strength"], text)

    def test_a_checked_limit_supports_the_conclusion(self):
        good, bad = cards(("member_stress", SECTION)), cards(("member_stress", {**SECTION, "allowable_sigma": "5 MPa"}))
        self.assertEqual(self.kinds("La sección resiste.", good), [])
        self.assertEqual(self.kinds("La sección resiste.", bad), ["strength"])
        self.assertEqual(self.kinds("La sección no resiste.", bad), [])
        none = {k: v for k, v in SECTION.items() if k != "allowable_sigma"}
        self.assertEqual(self.kinds("La sección resiste.", cards(("member_stress", none))), ["strength"])

    def test_a_failure_the_engine_found_is_always_said(self):
        """Live reply of the V8 deployment: "does **not** resist", right at 20.25 MPa against 12 MPa, was taken out."""
        good, bad = cards(("member_stress", SECTION)), cards(("member_stress", {**SECTION, "allowable_sigma": "5 MPa"}))
        for text in ("*Result:* It does **not** resist the moment.", "It does\u202fnot\u00a0resist.", "The section doesn\u2019t resist.", "It won't withstand it.",
                     "La sección **no** resiste.", "La sección no es segura.", "La sección no\u202fes adecuada.", "It is not safe."):
            self.assertEqual(self.kinds(text, bad), [], text)
        for text in ("It does **not** resist.", "La sección **no** resiste."):
            self.assertEqual(self.kinds(text, good), ["strength"], text)
            self.assertEqual(self.kinds(text), ["strength"], text)
        for text in ("La sección **resiste**.", "La sección\u202fes\u202fsegura.", "No es adecuada la carga, pero la sección es segura.", "It is **safe**."):
            self.assertEqual(self.kinds(text, bad), ["strength"], text)

    def test_a_deflection_limit_does_not_prove_strength(self):
        card = cards(("beam", {**BEAM, "EI": "40000 kN*m^2", "deflection_limit_ratio": 360}))
        self.assertEqual(self.kinds("La flecha cumple con L/360.", card), [])
        self.assertEqual(self.kinds("La viga resiste.", card), ["strength"])

    def test_a_quoted_document_is_not_our_conclusion(self):
        self.assertEqual(self.kinds("El proveedor declara que cumple (ficha.pdf, líneas 3-4).", [], sources=[{"path": "ficha.pdf", "text": "cumple"}]), [])

    def test_the_scope_is_stated_beside_the_result(self):
        self.assertIn("no está comprobada", self.beam[0]["scope"])
        self.assertIn("admisible indicado", cards(("member_stress", SECTION))[0]["scope"])
        self.assertEqual(cards(("ac_power", engine.EXAMPLES["ac_power"]))[0]["scope"], "")


class Sides(unittest.TestCase):
    """The first live check of a section came back turned: 20.25 MPa and "no resiste" where it is 10.125 MPa."""
    def read(self, text, b="0.4 m", h="0.2 m"):
        raw, sides = section.upright(json.dumps({"calc": "member_stress", "inputs": {"section": {"shape": "rectangle", "b": b, "h": h}, "M": "54 kN*m"}}), text)
        s = json.loads(raw)["inputs"]["section"]
        return s["b"], s["h"], sides is not None

    def test_the_order_of_the_person_decides(self):
        for text in ("Viga rectangular de 0.2 m por 0.4 m", "viga de 20 x 40 cm", "sección 200×400 mm", "0,2 m x 0,4 m", "a 0.2 m by 0.4 m beam", "0.2 m de base y 0.4 m de canto",
                     "canto de 0.4 m y base de 0.2 m", "base = 20 cm, peralte = 40 cm", "0.4 m deep, 0.2 m wide"):
            self.assertEqual(self.read(text), ("0.2 m", "0.4 m", True), text)
            self.assertEqual(self.read(text, "0.2 m", "0.4 m"), ("0.2 m", "0.4 m", True), text)

    def test_what_is_not_stated_or_is_ambiguous_is_left_alone(self):
        for text in ("Viga de 6 m", "sección 0.4 x 0.2 m (canto x base)", "viga de 0.2 x 0.4 m colocada de plano", "viga de 30 x 60 cm", "vigas de 20 x 40 cm y de 40 x 20 cm"):
            self.assertEqual(self.read(text), ("0.4 m", "0.2 m", False), text)


class Slips(unittest.TestCase):
    def test_a_value_changed_by_a_power_of_ten_is_seen(self):
        ask = "Momento de 54 kN·m, luz de 6 m y esfuerzo admisible de 12 MPa"
        for sent in ("54000 kN*m", "54 N*m", "5.4 kN*m"):
            self.assertEqual([s[0] for s in chat.slips({"M": sent}, ask)], ["M"], sent)
        for sent in ({"M": "54 kN*m"}, {"M": "54000 N*m"}, {"L": "600 cm"}, {"allowable_sigma": "12 N/mm^2"}, {"E": "200 GPa"}, {"M": "27 kN*m"}, {"x": "0 m"}, {"n": 3}):
            self.assertEqual(chat.slips(sent, ask), [], sent)


class UnnamedCodes(unittest.TestCase):
    def test_a_rule_of_a_code_that_nobody_names_is_withheld(self):
        cards = [{"calc": "member_stress", **engine.calculate("member_stress", SECTION), "request": {}}]
        for said in ("La norma no establece un límite de corte para esta carga, por lo que la viga pasa.", "El reglamento exige un factor de 1.5.", "The building code requires a larger section.",
                     "La viga cumple con la norma.", "The design complies with the applicable code.", "According to the standard, this is a safe value."):
            text, found = claims.review(said, cards, "Viga de 0.2 m por 0.4 m")
            self.assertEqual((text, [f["kind"] for f in found]), ("", ["norm"]), said)
        for said in ("La revisión completa debe hacerse según la norma aplicable.", "No se usó ninguna norma.", "Comprueba el límite que la norma exige en tu país.",
                     "A full check must be done according to the applicable code.", "Indica la norma que quieres usar."):
            self.assertEqual(claims.review(said, cards, "Viga de 0.2 m por 0.4 m"), (said, []), said)
        self.assertEqual(claims.review("La norma exige ese recubrimiento.", cards, "Usa ACI 318-19")[1], [])


class Hogging(Base):
    def test_the_model_is_told_the_sign_of_a_cantilever(self):
        beam = lambda kind, at: {"L": "5 m", "supports": [{"x": "0 m", "type": kind}] + ([{"x": "5 m", "type": "roller"}] if kind == "pin" else []), "loads": [{"type": "point", "x": at, "P": "10 kN"}]}
        for inputs, told in ((beam("fixed", "5 m"), True), (beam("pin", "2 m"), False)):
            fake = self.model([[chunk(calls=[call("ptah_calc", {"calc": "beam", "inputs": inputs})]), chunk(finish="tool_calls")], [chunk("Listo."), chunk(finish="stop")]])
            sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": "Viga de 5 m con 10 kN"}]}, headers={**self.operator(), **SID}).text)
            self.assertEqual("hogging" in str(fake.requests[1]["messages"]), told)


class Commas(unittest.TestCase):
    def test_a_latex_decimal_comma_is_a_point(self):
        self.assertEqual(chat.decimal_points(r"$h = 0{,}4$ y $\sigma = 10{,}125\ \text{MPa}$"), r"$h = 0.4$ y $\sigma = 10.125\ \text{MPa}$")
        self.assertEqual(chat.decimal_points("10{,}125 N"), "10.125 N")
        with unittest.mock.patch.object(i18n, "lang", return_value="en"):
            self.assertEqual(chat.decimal_points("10{,}125 N"), "10{,}125 N")  # thousands
            self.assertEqual(chat.decimal_points("0{,}4 m, 10{,}125 MPa"), "0.4 m, 10.125 MPa")


class LiveChat(Base):
    def test_a_verdict_on_strength_is_calculated_by_the_engine(self):
        """Live reply: "resiste", right but worked out in a sheet, so it was withheld from the reader."""
        ask = "Viga rectangular de 0.2 m por 0.4 m con momento de 54 kN·m y esfuerzo admisible de 12 MPa. ¿Resiste?"
        sheet = {"values": {"M": "54 kN*m", "b": "0.2 m", "h": "0.4 m"}, "steps": [{"name": "sigma", "expr": "6*M/(b*h^2)", "unit": "MPa"}]}
        said = "El esfuerzo es 10.125 MPa. La viga resiste."
        fake = self.model([[chunk(calls=[call("worksheet", sheet)]), chunk(finish="tool_calls")], [chunk(said), chunk(finish="stop")],
                           [chunk(calls=[call("ptah_calc", {"calc": "member_stress", "inputs": SECTION})]), chunk(finish="tool_calls")], [chunk(said), chunk(finish="stop")]])
        final = dict(sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ask}]}, headers={**self.operator(), **SID}).text))["final"]
        self.assertEqual((len(fake.requests), final["withheld"], [c["calc"] for c in final["cards"]]), (4, [], ["member_stress"]))
        self.assertIn("La viga resiste", final["text"])

    def test_a_sum_made_in_the_head_never_replaces_the_engine(self):
        """Live reply: 12.7 MPa worked out in the prose beside an engine result of 10.125 MPa."""
        ask = "A 0.2 m by 0.4 m rectangular beam has a moment of 54 kN*m and an allowable stress of 12 MPa. Does it resist?"
        use, wrong = [chunk(calls=[call("ptah_calc", {"calc": "member_stress", "inputs": SECTION})]), chunk(finish="tool_calls")], "The stress of 12.7 MPa exceeds the allowable 12 MPa."
        for second, kept in (("The maximum stress is 10.125 MPa, below the allowable 12 MPa.", True), (wrong, False)):
            fake = self.model([use, [chunk(wrong), chunk(finish="stop")], [chunk(second), chunk(finish="stop")]])
            final = dict(sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ask}]}, headers={**self.operator(), **SID, "X-Horus-Lang": "en"}).text))["final"]
            self.assertEqual(len(fake.requests), 3)
            self.assertNotIn("12.7", final["text"])
            self.assertEqual(final["text"] == second, kept)
            if not kept:
                for said in ("contradicted the calculation", "Maximum stress: **10.125 MPa**", "limit given: it complies"):
                    self.assertIn(said, final["text"])

    def test_a_moment_a_thousand_times_larger_never_reaches_the_engine_unseen(self):
        ask = "Viga rectangular de 0.2 m por 0.4 m con momento de 54 kN·m y esfuerzo admisible de 12 MPa. ¿Resiste?"
        send = lambda m: [chunk(calls=[call("ptah_calc", {"calc": "member_stress", "inputs": {**SECTION, "M": m}})]), chunk(finish="tool_calls")]
        fake = self.model([send("54000 kN*m"), send("54 kN*m"), [chunk("La sección resiste."), chunk(finish="stop")]])
        final = dict(sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ask}]}, headers={**self.operator(), **SID}).text))["final"]
        self.assertEqual([round(c["result"]["outputs"]["sigma_max_abs"]["value"], 3) for c in final["cards"]], [10.125])
        self.assertIn("the user wrote 54 kN·m, not 54000 kN*m", str(fake.requests[1]["messages"]))

    def test_a_turned_section_is_put_upright_and_said(self):
        ask = "Viga rectangular de 0.2 m por 0.4 m con momento de 54 kN·m y esfuerzo admisible de 12 MPa. ¿Resiste?"
        turned = {**SECTION, "section": {"shape": "rectangle", "b": "0.4 m", "h": "0.2 m"}}
        fake = self.model([[chunk(calls=[call("ptah_calc", {"calc": "member_stress", "inputs": turned})]), chunk(finish="tool_calls")], [chunk("La sección resiste."), chunk(finish="stop")]])
        final = dict(sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ask}]}, headers={**self.operator(), **SID}).text))["final"]
        self.assertAlmostEqual(final["cards"][0]["result"]["outputs"]["sigma_max_abs"]["value"], 10.125, 3)
        self.assertIn("base de 0.2 m y canto de 0.4 m", final["cards"][0]["read_as"])
        self.assertEqual(final["withheld"], [])
        self.assertIn('"depth_h": "0.4 m"', next(m["content"] for m in fake.requests[1]["messages"] if isinstance(m, dict) and m.get("role") == "tool"))

    def test_a_reply_in_the_other_language_is_asked_for_again_once(self):
        es = "La viga simplemente apoyada tiene un momento máximo de 54 kN·m en el centro del vano, y no se comprobó la resistencia de la sección."
        en = "The simply supported beam has a maximum moment of 54 kN·m at the middle of the span, and the strength of the section was not checked."
        fake = self.model([[chunk(calls=[call("ptah_calc", {"calc": "beam", "inputs": BEAM})]), chunk(finish="tool_calls")], [chunk(es), chunk(finish="stop")], [chunk(en), chunk(finish="stop")]])
        final = dict(sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ASK}]}, headers={**self.operator(), **SID, "X-Horus-Lang": "en"}).text))["final"]
        self.assertEqual((final["text"], len(fake.requests)), (en, 3))
        self.assertIn("[Reply in English.]", next(m["content"] for m in fake.requests[0]["messages"] if m["role"] == "user"))

    def test_model_and_card_describe_the_same_calculation(self):
        head = {**self.operator(), **SID}
        fake = self.model([[chunk(calls=[call("ptah_calc", {"calc": "beam", "inputs": BEAM})]), chunk(finish="tool_calls")], [chunk(LIVE), chunk(finish="stop")]])
        final = dict(sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ASK}]}, headers=head).text))["final"]
        told = next(m["content"] for m in fake.requests[1]["messages"] if isinstance(m, dict) and m.get("role") == "tool")
        seen = {int(n) for n in re.findall(r'(\d+) elements', told)} | {json.JSONDecoder().raw_decode(told)[0]["result"]["outputs"]["elements"]}
        self.assertEqual(seen, {final["cards"][0]["result"]["outputs"]["elements"]})
        self.assertEqual(seen, {160})
        self.assertNotIn("1991", final["text"])
        self.assertEqual((final["verdict"], len(final["withheld"])), ("PARTIAL", 3))
        self.assertIn("Retira afirmaciones sin respaldo", [s["title"] for s in final["steps"]])
        self.assertEqual(len(fake.requests), 2)  # the correction spends no quota

    def test_a_complex_problem_uses_the_same_mesh(self):
        ask = "Optimiza una viga continua, revisa cimentación, suelo, instalación eléctrica, costo, informe, plano BIM y cumplimiento. " * 3 + ASK
        self.model([[chunk(calls=[call("ptah_calc", {"calc": "beam", "inputs": BEAM})]), chunk(finish="tool_calls")], [chunk("M = 54 kN·m con 160 elementos."), chunk(finish="stop")]])
        ev = sse(self.http.post("/api/chat", json={"messages": [{"role": "user", "content": ask}]}, headers={**self.operator(), **SID}).text)
        self.assertEqual(dict(ev)["tool"]["result"]["result"]["outputs"]["elements"], 160)
        self.assertEqual(dict(ev)["final"]["withheld"], [])

    def test_the_instructions_carry_the_rules(self):
        fake = self.model([[chunk("Hola."), chunk(finish="stop")]])
        self.http.post("/api/chat", json={"messages": [{"role": "user", "content": "Hola"}]}, headers={**self.operator(), **SID})
        system = fake.requests[0]["messages"][0]["content"]
        for rule in ("number of elements", "Name a standard", "do not prove strength"):
            self.assertIn(rule, system)


if __name__ == "__main__":
    unittest.main()
