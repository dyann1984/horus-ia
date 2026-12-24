"""Projects in the account: whose they are, what is kept of them and what happens when two devices change the same one."""
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
try:
    import httpx
    from test_amonra import Base  # first: it points the history of runs at an empty directory
    from test_amonra_experience import FakeSupabase, jwt
    from amonra import accounts
    from amonra.project.run import execute
except ImportError as exc:  # the engine alone runs without the packages of the web
    raise unittest.SkipTest(f"needs the packages of the API: {exc}") from exc

PID = "3d8d3bd1-9f0b-4a53-8a3c-5b2a6f1c7e10"


class Fake(FakeSupabase):
    """Adds the two tables and the function of deploy/supabase-v9.sql (that file itself is tested on a real Postgres in web/tests)."""
    ready = True

    def __call__(self, request):
        path, params = request.url.path, request.url.params
        if request.headers.get("authorization", "")[7:] != self.token or "project" not in path:
            return super().__call__(request)
        if not self.ready:
            return httpx.Response(404, json={"code": "PGRST205", "message": "Could not find the table"})
        if path.endswith("/rpc/save_project"):
            b = json.loads(request.content)
            old = self.rows.get(b["p_id"])
            if (old["rev"] if old else 0) != b["p_base"]:
                return httpx.Response(200, json=0)
            versions = {v["n"]: v for v in b["p_versions"]} | {v["n"]: v for v in (old or {}).get("versions", [])}
            self.rows[b["p_id"]] = {"id": b["p_id"], "name": b["p_name"], "version": b["p_version"], "rev": b["p_base"] + 1, "updated": b["p_updated"], "body": b["p_body"],
                                    "versions": [versions[n] for n in sorted(versions)]}
            return httpx.Response(200, json=b["p_base"] + 1)
        if path.endswith("/project_versions"):
            return httpx.Response(200, json=[{"n": v["n"]} for v in self.rows.get(params["project_id"][3:], {}).get("versions", [])])
        if request.method == "DELETE":
            self.rows.pop(params["id"][3:], None)
            return httpx.Response(204)
        want = params.get("id")
        return httpx.Response(200, json=[r for k, r in self.rows.items() if want in (None, f"eq.{k}")])


def body(base=0, last=1, **change):
    spec = {"name": "Casa", "area": 100, "levels": 1}
    versions = [{"n": n, "at": n, "note": "x", "spec": {**spec, "area": 90 + 10 * n}, "origins": {"area": "tuyo"}} for n in range(1, last + 1)]
    return {"base": base, "version": last, "created": 1, "updated": 5, "text": "Casa de 100", "spec": versions[-1]["spec"], "origins": {"area": "tuyo"}, "progress": {"muros": 50}, "versions": versions, **change}


class TestAccountProjects(Base):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, SUPABASE_URL="https://demo.supabase.co", SUPABASE_ANON_KEY=jwt(role="anon"))
        self.fake = Fake()
        web = mock.patch.object(accounts, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(self.fake)))
        for p in (env, web):
            p.start()
            self.addCleanup(p.stop)
        self.url = f"/api/account/projects/{PID}"

    def enter(self):
        self.http.post("/api/account/login", json={"email": "ana@example.com", "password": "correct-horse"})

    def test_only_with_an_account(self):
        for method, url in (("GET", "/api/account/projects"), ("GET", self.url), ("DELETE", self.url)):
            self.assertEqual(self.http.request(method, url).status_code, 401)
        self.assertEqual(self.http.put(self.url, json=body()).status_code, 401)
        self.assertEqual(self.fake.rows, {})

    def test_what_is_kept_is_enough_to_calculate_it_again(self):
        self.enter()
        self.assertEqual(self.http.put(self.url, json=body()).json(), {"saved": True, "rev": 1})
        got = self.http.get(self.url).json()
        self.assertEqual(set(got["body"]), {"created", "text", "spec", "origins", "progress"})
        again = execute(got["body"]["spec"], got["body"]["origins"])["summary"]
        self.assertEqual(json.loads(json.dumps(again)), got["versions"][0]["body"]["summary"])
        self.assertEqual(self.http.get("/api/account/projects").json()["projects"][0]["rev"], 1)
        self.assertTrue(all(t == self.fake.token for _, path, t in self.fake.seen if path.startswith("/rest/")))

    def test_a_figure_of_the_browser_is_refused(self):
        self.enter()
        lie = body()
        lie["versions"][0]["summary"] = {"total": 1}
        self.assertEqual(self.http.put(self.url, json=lie).status_code, 422)

    def test_the_second_device_does_not_overwrite_the_first(self):
        self.enter()
        self.http.put(self.url, json=body())
        self.assertEqual(self.http.put(self.url, json=body(1, 2)).json(), {"saved": True, "rev": 2})
        late = body(1, 2, progress={"muros": 100})
        self.assertEqual(self.http.put(self.url, json=late).json(), {"saved": False, "rev": 0})
        got = self.http.get(self.url).json()
        self.assertEqual((got["rev"], got["body"]["progress"], [v["n"] for v in got["versions"]]), (2, {"muros": 50}, [1, 2]))

    def test_only_new_versions_are_calculated(self):
        self.enter()
        self.http.put(self.url, json=body())
        with mock.patch("amonra.app.projects.execute", side_effect=execute) as run:
            self.http.put(self.url, json=body(1, 3))
        self.assertEqual(run.call_count, 2)

    def test_deleted_and_unknown_are_the_same_answer(self):
        self.enter()
        self.http.put(self.url, json=body())
        self.assertEqual(self.http.delete(self.url).status_code, 200)
        self.assertEqual(self.http.get(self.url).status_code, 404)
        self.assertEqual(self.http.get("/api/account/projects/x&select=*").status_code, 422)

    def test_a_server_without_the_tables_says_so(self):
        self.enter()
        self.fake.ready = False
        got = self.http.get("/api/account/projects")
        self.assertEqual(got.status_code, 503)
        self.assertIn("todavía no están activos", got.json()["error"])

    def test_a_wrong_datum_is_refused(self):
        self.enter()
        wrong = body()
        wrong["spec"] = {"area": 5}
        self.assertEqual(self.http.put(self.url, json=wrong).status_code, 422)
        self.assertEqual(self.fake.rows, {})


del Base, FakeSupabase  # their own module runs their tests

if __name__ == "__main__":
    unittest.main()
