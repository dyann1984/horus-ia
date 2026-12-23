"""V7 RA experience: problem reading, numerical maths, trace of events, workspaces, reports and accounts."""
import base64
import json
import math
import os
import time
import unittest
from unittest import mock

import httpx

from amonra import accounts, chat, mathlab, reader, spaces
from anubis import ooxml
from test_amonra import SID, Base, call, chunk, sse


class Reader(unittest.TestCase):
    def test_reads_complete_problems(self):
        r = reader.read("Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?")
        self.assertEqual((r["calc"], r["inputs"]["L"], r["inputs"]["loads"]), ("beam", "6 m", [{"type": "udl", "w": "12 kN/m"}]))
        r = reader.read("Voladizo de 2,5 m con 10 kN en el extremo libre")
        self.assertEqual((r["inputs"]["supports"], r["inputs"]["loads"][0]["x"]), ([{"x": "0 m", "type": "fixed"}], "2.5 m"))
        r = reader.read("Potencia de un motor trifásico de 480 V y 125 A con factor de potencia 0.86")
        self.assertEqual(r["inputs"], {"phases": 3, "V": "480 V", "I": "125 A", "pf": 0.86})

    def test_never_guesses(self):
        for text in ("Una viga simplemente apoyada de 6 m lleva 12 kN/m y 5 kN en el centro",  # a load it does not place
                     "Una viga simplemente apoyada de 6 m lleva 10 kN",  # where is the load?
                     "Una viga de 6 m lleva 12 kN/m",  # supports not given
                     "Una viga simplemente apoyada de 6 m lleva 12 kN/m con EI de 20000 kN·m²",
                     "Una viga simplemente apoyada de 6 m no lleva 12 kN/m",
                     "Una viga simplemente apoyada de 6 m lleva 1,500 N/m",
                     "Una viga simplemente apoyada de 6 m lleva 12 kN/m a 2",
                     "Voladizo de 3 m con 5 kN en el centro",
                     "Potencia trifásica de 480 V y 125 A", "Hola"):
            with self.subTest(text):
                self.assertIsNone(reader.read(text))

    def test_curves(self):
        self.assertEqual(reader.read_curve("Grafica x^2 - 4 entre -5 y 5"), {"expression": "x^2 - 4", "a": -5.0, "b": 5.0, "given": True})
        self.assertFalse(reader.read_curve("Grafica la función f(x) = sen(x)")["given"])
        self.assertIsNone(reader.read_curve("Grafica x^2 entre hoy y mañana"))
        self.assertIsNone(reader.read_curve("Grafica las ventas"))


class Maths(unittest.TestCase):
    def test_values_match_known_results(self):
        s = mathlab.study("x^2 - 4", -5, 5)
        self.assertEqual([round(r, 9) for r in s["roots"]], [-2, 2])
        self.assertAlmostEqual(s["integral"], 250 / 3 - 40, places=8)
        self.assertAlmostEqual(mathlab.study("sin(x)", 0, math.pi)["integral"], 2, places=9)
        fn, _ = mathlab.compile_expr("-2^2 + 3x")
        self.assertEqual(fn(1.0), -1.0)  # the power goes before the sign, as in mathematics
        self.assertAlmostEqual(mathlab.compile_expr("2sen(x) + 1.5e-3")[0](math.pi / 2), 2.0015)

    def test_poles_are_not_roots_and_have_no_integral(self):
        s = mathlab.study("1/(x-0.3)", -1, 1)
        self.assertEqual((s["roots"], s["integral"]), ([], None))
        self.assertIsNone(mathlab.study("ln(x)", -1, 1)["integral"])
        self.assertEqual(mathlab.study("tan(x)", 1, 2)["roots"], [])

    def test_hostile_expressions(self):
        for bad in ("__import__('os')", "x.real", "9**9**9**9**9", "(lambda: 1)()", "y+1", "x if x else 1", "[x]", "x" * 300,
                    "open(x)", "1" + "+1" * 99, "", "x = 2", "sin(x, x)"):
            with self.subTest(bad), self.assertRaises(mathlab.MathError):
                mathlab.study(bad)


class Experience(Base):
    def say(self, text, headers=None, **more):
        r = self.http.post("/api/chat", json={"messages": [{"role": "user", "content": text}], **more}, headers={**SID, **(headers or {})})
        self.assertEqual(r.status_code, 200, r.text)
        return sse(r.text)

    def test_solves_without_a_model_and_says_so(self):
        ev = self.say("Una viga simplemente apoyada de 6 m lleva 12 kN/m. ¿Cuál es el momento máximo?")
        final = dict(ev)["final"]
        self.assertEqual((final["mode"], final["verdict"], final["tokens"]), ("deterministic", "TRACED", 0))
        self.assertIn("**54 kN·m**", final["text"])
        self.assertIn("no tiene ahora un modelo", final["note"])
        self.assertEqual(final["cards"][0]["diagram"]["kind"], "beam")
        # what was streamed is exactly what the answer stores
        self.assertEqual([d for n, d in ev if n == "step"], final["steps"])
        self.assertEqual([s["phase"] for s in final["steps"]], ["receive", "classify", "select", "work", "verify", "verify", "answer"])
        self.assertEqual([s["module"] for s in final["steps"] if s["phase"] in ("work", "verify")], ["ATLAS", "AEGIS", "AMUN"])

    def test_curve_in_the_conversation(self):
        final = dict(self.say("Grafica x^2 - 4 entre -5 y 5"))["final"]
        self.assertEqual((final["verdict"], len(final["curves"]), len(final["curves"][0]["x"])), ("NUMERIC", 1, 241))

    def test_manual_specialists(self):
        final = dict(self.say("Analiza el costo de una viga", specialists=["MIDAS"]))["final"]
        self.assertTrue(final["plan"]["manual"])
        self.assertEqual(final["plan"]["agents"], ["HORUS CORE", "MIDAS", "AEGIS", "OSIRIS"])
        self.assertTrue(all(c["agent"] == "MIDAS" for c in final["plan"]["calculators"]))
        r = self.http.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}], "specialists": ["ZEUS"]})
        self.assertEqual(r.status_code, 422)

    def test_documents_are_read_and_cited_in_the_trace(self):
        doc = {"name": "memoria.txt", "data": base64.b64encode("La luz de la viga V-1 es de 6 m.".encode()).decode()}
        final = dict(self.say("¿Cuál es la luz de la viga V-1?", documents=[doc]))["final"]
        self.assertEqual(final["sources"][0]["path"], "memoria.txt")
        self.assertEqual({"ANUBIS", "THOTH"} - {s["module"] for s in final["steps"]}, set())

    def test_model_run_leaves_a_trace_with_the_full_result(self):
        head = self.operator()
        args = {"calc": "beam", "inputs": {"L": "6 m", "supports": [{"x": "0 m", "type": "pin"}, {"x": "6 m", "type": "roller"}],
                                           "loads": [{"type": "udl", "w": "10 kN/m"}]}}
        self.model([[chunk(calls=[call("ptah_calc", args)]), chunk(finish="tool_calls")],
                    [chunk("El momento es $45\\ \\text{kN·m}$."), chunk(finish="stop")]])
        final = dict(self.say("viga", head, space="engineering"))["final"]
        self.assertEqual(final["verdict"], "TRACED")
        self.assertEqual(final["cards"][0]["request"]["calc"], "beam")
        self.assertEqual([s["module"] for s in final["steps"]],
                         ["HORUS CORE", "HORUS CORE", "ORACLE", "HORUS CORE", "ATLAS", "AEGIS", "HORUS CORE", "AMUN", "HORUS CORE"])
        self.assertTrue(all(s["state"] != "running" for s in final["steps"]))

    def test_the_model_can_study_a_function(self):
        head = self.operator()
        self.model([[chunk(calls=[call("math_study", {"expression": "x^2-4", "a": 0, "b": 5})]), chunk(finish="tool_calls")],
                    [chunk("La raíz es 2."), chunk(finish="stop")]])
        final = dict(self.say("raíz de x^2-4", head))["final"]
        self.assertEqual((final["verdict"], final["curves"][0]["roots"]), ("NUMERIC", [2.0]))

    def test_modules_are_measured_and_spaces_are_honest(self):
        agents = {a["id"]: a for a in self.http.get("/api/agents").json()["agents"]}
        self.assertEqual((agents["PTAH"]["checks_passed"], len(agents["PTAH"]["tools"])), (27, 27))
        for name in ("AEGIS", "AMUN", "ANUBIS", "ORACLE", "OSIRIS", "THOTH"):
            self.assertEqual((agents[name]["state"], agents[name]["kind"]), ("ready", "deterministic"), agents[name]["failures"])
        got = self.http.get("/api/spaces").json()["spaces"]
        self.assertEqual({s["id"] for s in got}, set(spaces.SPACES))
        for c in (c for s in got for c in s["capabilities"]):
            self.assertEqual(c["available"], c["state"] == "ready")  # no model here
        self.assertTrue(set(chat.WORKERS) <= set(chat.SPECIALISTS))

    def test_conversation_reports_recalculate(self):
        calc = {"calc": "ac_power", "inputs": {"phases": 3, "V": "480 V", "I": "125 A", "pf": 0.86}}
        body = {"title": "Prueba", "messages": [{"role": "user", "text": "=2+2"}, {
            "role": "assistant", "text": "# Potencia\n\n- **89 kW**\n\n| a | b |\n|---|---|\n| 1 | 2 |", "calcs": [calc]}]}
        word = self.http.post("/api/report/conversation", json={**body, "format": "docx"})
        self.assertEqual(word.status_code, 200, word.text[:200])
        self.assertIn("Potencia CA", ooxml.read_docx(word.content)["text"])
        book = self.http.post("/api/report/conversation", json={**body, "format": "xlsx"})
        self.assertEqual(book.status_code, 200, book.text[:200])
        self.assertEqual(len(ooxml.read_xlsx(book.content)["sheets"]), 2)
        self.assertEqual(self.http.post("/api/report/conversation", json={"title": "x", "messages": []}).status_code, 422)

    def test_traffic_is_counted_without_unknown_paths(self):
        self.http.get("/api/health")
        self.http.get("/api/nope")
        routes = [t["route"] for t in self.http.get("/api/metrics").json()["traffic"]]
        self.assertIn("GET /api/health", routes)
        self.assertFalse(any("nope" in r for r in routes))


def jwt(**claims):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{part({'alg': 'none'})}.{part(claims)}.x"


class FakeSupabase:
    """The parts of Supabase the API calls, with the shapes its documentation gives."""

    def __init__(self):
        self.rows, self.used, self.seen = {}, 0, []
        self.token = jwt(sub="u1", exp=time.time() + 3600)

    def __call__(self, request):
        path, token = request.url.path, request.headers.get("authorization", "")[7:]
        self.seen.append((request.method, path, token))
        body = json.loads(request.content) if request.content else {}
        session = {"access_token": self.token, "refresh_token": "r1", "user": {"id": "u1", "email": "ana@example.com"}}
        if path == "/auth/v1/signup":
            return httpx.Response(200, json={"id": "u1"})
        if path == "/auth/v1/token":
            good = body.get("password") == "correct-horse" or body.get("refresh_token") == "r1"
            return httpx.Response(200, json=session) if good else httpx.Response(400, json={"error_code": "invalid_credentials"})
        if token != self.token:
            return httpx.Response(401, json={})
        if path == "/auth/v1/user":
            return httpx.Response(200, json=session["user"])
        if path == "/auth/v1/logout":
            return httpx.Response(204)
        if path == "/rest/v1/rpc/take_message":
            self.used += 1
            return httpx.Response(200, json=self.used <= body["allowed"])
        if request.method == "POST":
            self.rows[body["id"]] = body
            return httpx.Response(201)
        if request.method == "DELETE":
            self.rows.pop(request.url.params["id"][3:], None)
            return httpx.Response(204)
        want = request.url.params.get("id")
        return httpx.Response(200, json=[r for k, r in self.rows.items() if want in (None, f"eq.{k}")])


CID = "0b0e8f6e-3f3c-4b7e-9a61-0d0f6f3c2a11"


class Accounts(Base):
    def setUp(self):
        super().setUp()
        for k in ("SUPABASE_URL", "SUPABASE_ANON_KEY"):
            os.environ.pop(k, None)

    def turn_on(self):
        os.environ.update(SUPABASE_URL="https://demo.supabase.co", SUPABASE_ANON_KEY=jwt(role="anon"))
        fake = FakeSupabase()
        p = mock.patch.object(accounts, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake)))
        p.start()
        self.addCleanup(p.stop)
        return fake

    def login(self):
        return self.http.post("/api/account/login", json={"email": "ana@example.com", "password": "correct-horse"})

    def test_off_without_settings_and_never_with_a_service_key(self):
        self.assertEqual(self.http.get("/api/account").json(), {"configured": False, "user": None})
        self.assertEqual(self.login().status_code, 503)
        for key in (jwt(role="service_role"), "sb_secret_abc"):
            os.environ.update(SUPABASE_URL="https://demo.supabase.co", SUPABASE_ANON_KEY=key)
            self.assertFalse(accounts.configured())

    def test_session_lives_in_httponly_cookies(self):
        fake = self.turn_on()
        r = self.login()
        self.assertEqual(r.json()["user"], {"email": "ana@example.com"})
        self.assertNotIn(fake.token, r.text)
        for c in r.headers.get_list("set-cookie"):
            self.assertIn("HttpOnly", c)
            self.assertIn("SameSite=lax", c)
        self.assertEqual(self.http.get("/api/account").json()["user"], {"email": "ana@example.com"})
        self.http.delete("/api/account")
        self.assertIsNone(self.http.get("/api/account").json()["user"])

    def test_wrong_password_and_confirmation(self):
        self.turn_on()
        bad = self.http.post("/api/account/login", json={"email": "ana@example.com", "password": "wrong-password"})
        self.assertEqual((bad.status_code, "set-cookie" in bad.headers), (401, False))
        new = self.http.post("/api/account/signup", json={"email": "ana@example.com", "password": "correct-horse"})
        self.assertTrue(new.json()["confirm"])
        self.assertEqual(self.http.post("/api/account/admin", json={"email": "a@b.co", "password": "x" * 12}).status_code, 422)

    def test_an_expired_session_is_renewed(self):
        fake = self.turn_on()
        self.http.cookies.set("horus_at", jwt(sub="u1", exp=1), path="/api")
        self.http.cookies.set("horus_rt", "r1", path="/api")
        r = self.http.get("/api/account")
        self.assertEqual(r.json()["user"], {"email": "ana@example.com"})
        self.assertIn(fake.token, " ".join(r.headers.get_list("set-cookie")))

    def test_conversations_use_the_persons_own_token(self):
        fake = self.turn_on()
        body = {"title": "Viga", "space": "general", "updated": 5, "body": {"messages": []}}
        self.assertEqual(self.http.put(f"/api/conversations/{CID}", json=body).status_code, 401)
        self.login()
        self.assertEqual(self.http.put(f"/api/conversations/{CID}", json=body).status_code, 200)
        self.assertEqual(self.http.get("/api/conversations").json()["conversations"][0]["title"], "Viga")
        self.assertEqual(self.http.get(f"/api/conversations/{CID}").json()["updated"], 5)
        self.assertTrue(all(t == fake.token for _, path, t in fake.seen if path.startswith("/rest/")))
        self.assertEqual(self.http.get("/api/conversations/x&select=*").status_code, 422)
        self.http.delete(f"/api/conversations/{CID}")
        self.assertEqual(self.http.get(f"/api/conversations/{CID}").status_code, 404)

    def test_members_have_a_daily_allowance(self):
        fake = self.turn_on()
        ask = {"messages": [{"role": "user", "content": "hola"}]}
        self.model([[chunk("Hola."), chunk(finish="stop")]])
        self.assertEqual(dict(sse(self.http.post("/api/chat", json=ask).text))["final"]["reason"], "needs_access")
        self.login()
        self.assertEqual(dict(sse(self.http.post("/api/chat", json=ask).text))["final"]["mode"], "model")
        fake.used = 1000
        self.assertEqual(dict(sse(self.http.post("/api/chat", json=ask).text))["final"]["reason"], "allowance")

    def test_a_forged_cookie_is_a_visitor(self):
        self.turn_on()
        self.model([])
        self.http.cookies.set("horus_at", jwt(sub="u1", exp=time.time() + 999, role="authenticated"), path="/api")
        self.assertFalse(self.http.get("/api/me").json()["can_chat"])


if __name__ == "__main__":
    unittest.main()
