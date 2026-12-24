"""The project routes of the API, over HTTP."""
import hashlib
import json
import unittest

try:
    from tests.test_amonra import Base
except ImportError:
    from test_amonra import Base


def events(text):
    return [(b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:])) for b in text.strip().split("\n\n")]


class ProjectApi(Base):
    def test_from_a_sentence_to_a_file(self):
        a = self.http.post("/api/project/brief", json={"text": "Casa de 100 m2 en Puebla con 2 recámaras"}).json()
        origins = {k: "texto" for k in a["said"]}
        run = self.http.post("/api/project/run", json={"spec": a["spec"], "origins": origins}, headers={"X-Horus-Session": "s" * 32})
        got = events(run.text)
        self.assertEqual(got[-1][0], "final")
        self.assertEqual([d["id"] for e, d in got if e == "task" and d["state"] != "running"], [t["id"] for t in got[-1][1]["tasks"]])
        f = self.http.post("/api/project/file", json={"spec": a["spec"], "origins": origins, "format": "csv", "version": 2})
        seal = json.loads(f.headers["X-Horus-Integrity"])
        self.assertEqual(seal["sha256"], hashlib.sha256(f.content).hexdigest())
        self.assertIn(str(got[-1][1]["budget"]["total"]), f.text)
        kinds = [r["kind"] for r in self.http.get("/api/history", headers={"X-Horus-Session": "s" * 32}).json()["runs"]]
        self.assertEqual(kinds, ["project"])

    def test_wrong_requests_say_why(self):
        for path, body in (("run", {"spec": {"area": 9000}}), ("run", {"spec": {"area": 45, "bedrooms": 5, "bathrooms": 4, "extra": 1}}), ("compare", {"spec": {"area": 100}, "variants": [{"name": "x", "change": {"prices": 2}}]}),
                           ("file", {"spec": {"area": 45, "bedrooms": 5, "bathrooms": 4}, "format": "pdf"}), ("brief", {"text": "hola"}), ("run", {"spec": {"start": "2026-02-31"}}), ("file", {"spec": {"start": "2026-02-31"}, "format": "csv"})):
            r = self.http.post(f"/api/project/{path}", json=body)
            self.assertEqual(r.status_code, 422, path)
            self.assertTrue(r.json()["error"])
        last = events(self.http.post("/api/project/run", json={"spec": {"area": 45, "bedrooms": 5, "bathrooms": 4}}).text)[-1]
        self.assertEqual(last[0], "error")
        self.assertIn("no cabe", last[1]["error"])

    def test_a_credential_is_not_accepted(self):
        self.assertEqual(self.http.post("/api/project/brief", json={"text": "casa de 100 m2 " + "gsk_" + "a1B2" * 13}).status_code, 422)

    def test_search_and_areas(self):
        self.assertEqual(self.http.post("/api/project/search", json={"spec": {"area": 120}}).json()["tried"], 36)
        self.assertEqual(len(self.http.get("/api/disciplines").json()["areas"]), 12)
        self.assertIn("budget", self.http.get("/api/project/options").json()["fields"])


if __name__ == "__main__":
    unittest.main()
