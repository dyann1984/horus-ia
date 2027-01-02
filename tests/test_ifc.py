"""The IFC check, the writer given to the worker, and both inside the whole loop. Synthetic sites only."""
import contextlib
import io
import json
import os
import re
import tempfile
import types
import unittest
from unittest import mock

import harness
from ptah import ifc
from sphinx import bim, delivery
from sphinx.guard import Guard
from fakes import FakeSession, step
from test_harness import HarnessCase

HOME = tempfile.TemporaryDirectory()  # where the writer under test leaves its second copies
SQUARE = [(0, 0), (40, 0), (40, 20), (0, 20)]


def writer():
    module = types.ModuleType("horus_ifc")
    module.__file__ = os.path.join(HOME.name, "horus_ifc.py")
    exec(compile(bim.source(), "horus_ifc.py", "exec"), module.__dict__)  # nosec B102 - our own file, as the container gets it
    return module


def built(change=None, **building) -> bytes:
    """A site with one building and two property sets; `change(model, building id)` may add more."""
    m = writer().Model("P", site="S")
    args = {"footprint": SQUARE, "z": 0, "height": 9, "storeys": [0, 4.5], **building}
    b = m.add("IfcBuilding", "B1", m.site, **args)
    m.pset(b, "Identity", {"Id": "B1", "Phase": 1, "Area": 1600.0})
    m.pset(m.site, "Lines", {"json": json.dumps({"lines": [{"id": "a", "at": [[0, 0], [5, 5]]}]})})
    if change:
        change(m, b)
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
        m.save(os.path.join(d, "x.ifc"))
        with open(os.path.join(d, "x.ifc"), "rb") as f:
            return f.read()


def errors(data, references=()):
    return " | ".join(ifc.check(data, references)[0])


class Writer(unittest.TestCase):
    def test_what_it_writes_passes(self):
        self.assertEqual(errors(built()), "")

    def test_texts_survive(self):
        hard = "L'Aquila \\ \"x\" ñ 中; #9 (a)"
        data = built(lambda m, b: m.pset(b, "T", {"t": hard, "long": "y" * 300, "yes": True}))
        self.assertEqual(errors(data), "")
        self.assertTrue(data.isascii())
        model = ifc.Model(data)
        values = next(s["T"] for s in ifc.psets(model).values() if "T" in s)
        self.assertEqual((values["t"], values["long"], values["yes"]), (hard, "y" * 300, "T"))

    def test_elements_below_grade_and_numbers(self):
        def more(m, b):
            m.add("IfcWall", "W", b, footprint=SQUARE, height=1e-5)
            m.add("IfcBuilding", "Basin", m.site, footprint=SQUARE, z=-0.3, height=0.3, storeys=[0])
        self.assertEqual(errors(built(more)), "")

    def test_wrong_use_is_refused_with_a_reason(self):
        m = writer().Model("P")
        for call in (lambda: m.add("IfcHouse", "x", m.site), lambda: m.add("IfcBuilding", "x", m.site, footprint=SQUARE),
                     lambda: m.add("IfcBuilding", "x", m.site, footprint=[(0, 0), (1, 1)], height=2),
                     lambda: m.pset(m.site, "S", {"a": [1]})):
            self.assertRaises((ValueError, TypeError), call)


    def test_flat_objects_and_new_names(self):
        def more(m, b):
            b.Name = "Renamed"
            m.add("IfcBuilding", "Yard", m.site, footprint=SQUARE, height=0, storeys=[0])
        data = built(more)
        self.assertEqual(errors(data), "")
        self.assertIn(b"$,'Renamed',$", data)
        self.assertIn(b"0.,-0.3))" if b"0.,-0.3))" in data else b"0.0,-0.3))", data)


class Syntax(unittest.TestCase):
    def test_escaped_quote_that_stopped_the_reader(self):
        """Run 7: a JSON text with \\" inside a STEP string; IfcOpenShell cannot read such a file at all."""
        data = built().replace(b'"lines"', b'\\"lines\\"')
        self.assertIn("illegal backslash", errors(data))

    def test_types_counts_and_nesting(self):
        good = built().decode()
        for old, new, said in (
                ("IFCREAL(1600.0)", "1600.", "needs a typed value"), ("IFCREAL(1600.0)", "IFCREAL(1600)", "real number"),
                ("$,'B1',", "'B1',", "requires 12 attributes, found 11"), ("IFCBUILDING(", "IFCBUILDINGS(", "does not exist"),
                ("IFCDIRECTION((0.,0.,1.))", "IFCROOT($,$,$,$)", "is abstract"), (".METRE.", ".METER.", "needs one of"),
                ("IFCUNITASSIGNMENT((#1,", "IFCUNITASSIGNMENT((IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.),", "inside another record"),
                (",.AREA.,$,", ",", ""), ("IFCPROJECT(", "// note\n#900=IFCPROJECT(", "")):
            if said and old in good:
                with self.subTest(new=new):
                    self.assertIn(said, errors(good.replace(old, new, 1).encode()))
        self.assertIn("FILE_NAME needs 7", errors(good.replace("'HORUS','HORUS',''", "'',''").encode()))

    def test_reference_to_the_wrong_class(self):
        good = built().decode()
        placed = re.search(r"IFCEXTRUDEDAREASOLID\(#(\d+),", good).group(1)
        self.assertIn("SweptArea needs a reference to IFCPROFILEDEF", errors(good.replace(f"SOLID(#{placed},", "SOLID(#1,").encode()))


class Meaning(unittest.TestCase):
    def test_footprints(self):
        bow = [(0, 0), (40, 20), (40, 0), (0, 20)]
        self.assertIn("crosses or touches itself", errors(built(footprint=[(0, 0), (40, 20), (40, 0), (0, 21)])))
        self.assertRaises(ValueError, built, footprint=bow)  # its signed area is zero
        concave = [(0, 0), (40, 0), (40, 20), (20, 20), (20, 10), (0, 10)]
        self.assertEqual(errors(built(footprint=concave)), "")
        self.assertEqual(errors(built(footprint=concave[::-1])), "")

    def test_storeys(self):
        self.assertIn("outside its solid (0 to 9)", errors(built(storeys=[0, 12])))
        self.assertIn("same elevation", errors(built(storeys=[0, 0])))

    def test_tree_sets_ids_and_json(self):
        good = built().decode()
        ids = re.findall(r"IFCBUILDING\('([^']{22})'", good) + re.findall(r"IFCSITE\('([^']{22})'", good)
        self.assertIn("GlobalId repeated", errors(good.replace(ids[0], ids[1]).encode()))
        self.assertIn("is not valid: 22 characters", errors(good.replace(ids[0], "9" + ids[0][1:]).encode()))
        lost = re.sub(r"#\d+=IFCRELAGGREGATES[^;]*;\n", "", good, count=1)
        self.assertIn("is not under the project", errors(lost.encode()))
        loose = re.sub(r"#\d+=IFCRELDEFINESBYPROPERTIES[^;]*;\n", "", good, count=1)
        self.assertIn("is not attached to any object", errors(loose.encode()))
        self.assertIn("JSON that does not parse", errors(good.replace('"id": "a"', '"id": a').encode()))
        self.assertIn("no length unit", errors(good.replace(".LENGTHUNIT.,$,.METRE.", ".MASSUNIT.,.KILO.,.GRAM.").encode()))

    def test_gross_floor_area(self):
        def floors(value):
            return errors(built(lambda m, b: m.pset(b, "Areas", {"GrossFloorAreaM2": value})))
        self.assertEqual(floors(1600.0), "")
        self.assertEqual(floors(1610.0), "")  # inside 1 %
        self.assertIn("is 800, but its footprint of 800 m2 x 2 storey(s) gives 1600", floors(800.0))

    def test_other_schemas_get_syntax_and_meaning_only(self):
        self.assertEqual(errors(built().replace(b"'IFC4'", b"'IFC4X3_ADD2'")), "")


class Conventions(unittest.TestCase):
    def test_what_every_example_object_has_is_expected(self):
        example = (("example.ifc", built()),)
        self.assertEqual(errors(built(), example), "")
        bare = writer().Model("P")
        bare.add("IfcBuilding", "B9", bare.site)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            bare.save(os.path.join(d, "x.ifc"))
            with open(os.path.join(d, "x.ifc"), "rb") as f:
                said = errors(f.read(), example)
        for part in ("Identity.Area, Identity.Id, Identity.Phase", "no Body representation", "no IFCBUILDINGSTOREY under it", "Lines.json"):
            self.assertIn(part, said)

    def test_schema_unit_and_kind_of_value(self):
        example, good = (("example.ifc", built()),), built().decode()
        for old, new, said in (("'IFC4'", "'IFC2X3'", "the file is IFC2X3, but example.ifc is IFC4"),
                               (".LENGTHUNIT.,$", ".LENGTHUNIT.,.MILLI.", "length unit is MILLI METRE, but example.ifc uses METRE"),
                               ("IFCINTEGER(1)", "IFCLABEL('1')", "Identity.Phase is a text, but example.ifc has a number there")):
            self.assertIn(said, errors(good.replace(old, new).encode(), example))
            self.assertEqual(errors(good.replace(old, new).encode()).replace("B1", ""), "", new)  # without an example: no rule

    def test_a_broken_example_sets_no_rule(self):
        self.assertEqual(errors(built(), (("example.ifc", b"nonsense"),)), "")


class Session(HarnessCase):
    TASK = ("Model the site. Inputs: `docs/example.ifc`, `submission/model.ifc` (an empty site). "
            "Write the finished model to `submission/model.ifc`.")

    def files(self):
        m = writer().Model("empty")
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            m.save(os.path.join(d, "x.ifc"))
            with open(os.path.join(d, "x.ifc"), "rb") as f:
                empty = f.read()
        return {"/app/docs/example.ifc": built(), "/app/submission/model.ifc": empty}

    async def test_references_and_offer(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        known = ["./docs/example.ifc", "./submission/model.ifc"]
        found = await bim.references(session, known, delivery.starting_files(self.TASK, known))
        self.assertEqual([n for n, _ in found], ["example.ifc"])
        self.assertIn("horus_ifc", await bim.offer(session))
        self.assertIn(b"IFCBUILDING': 12", session.fs["/tmp/horus_sphinx/scripts/horus_ifc.py"])

    async def test_the_worker_is_told_and_a_good_file_is_delivered(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        bad = built().replace(b'"lines"', b'\\"lines\\"').decode()
        good = built().decode()
        path = "/app/submission/model.ifc"
        final = await self.solve([step("plan"), step(calls=[("read_file", {"path": "docs/example.ifc"})]),
                                  step(calls=[("write_file", {"path": path, "content": bad})]),
                                  step(calls=[("write_file", {"path": path, "content": good})]), step("Model written."), step("PASS")],
                                 session=session)
        self.assertIn("import horus_ifc", self.model.requests[1]["messages"][1]["content"])
        self.assertIn("illegal backslash", self.model.requests[3]["messages"][-1]["content"])
        self.assertIn("Model written.", final)
        self.assertEqual(session.fs[path].decode(), good)

    async def test_an_unreadable_file_is_sent_back_and_never_claimed(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        bad = built().replace(b'"lines"', b'\\"lines\\"').decode()
        script = [step("plan"), step(calls=[("read_file", {"path": "docs/example.ifc"})]),
                  step(calls=[("write_file", {"path": "/app/submission/model.ifc", "content": bad})])] + [step("All done.")] * 12
        final = await self.solve(script, session=session)
        self.assertTrue(final.startswith("INCOMPLETE"), final)
        self.assertIn("illegal backslash", final)

    async def test_other_tasks_see_nothing_of_it(self):
        await self.solve([step("plan"), step("done"), step("PASS")])
        self.assertNotIn("horus_ifc", self.model.requests[1]["messages"][1]["content"])

    async def test_guard_restores_only_files_that_pass(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        path = "/app/submission/model.ifc"

        async def changed():
            return {p: len(session.fs[p]) for p in session.modified}
        guard = Guard(session, [delivery.Item("submission/model.ifc", True)], [], self.TASK, changed)
        await session.write_file(path, built().replace(b"IFCREAL(1600.0)", b"1600."))
        self.assertIn("does not open", await guard.observe())
        self.assertEqual(guard.best, {})

    async def test_guard_keeps_the_last_readable_model(self):
        """Run 8: a readable model without its property sets was overwritten by text no reader opens, and later removed."""
        session = FakeSession(instruction=self.TASK, files=self.files())
        path = "/app/submission/model.ifc"

        async def changed():
            return {p: len(session.fs[p]) for p in session.modified if p in session.fs}
        token = ifc.REFERENCES.set((("example.ifc", built()),))
        self.addCleanup(ifc.REFERENCES.reset, token)
        guard = Guard(session, [delivery.Item("submission/model.ifc", True)], [], self.TASK, changed)
        rough = re.sub(r"#\d+=IFC(?:PROPERTY|RELDEFINES)[^\n]*\n", "", built().decode().replace("\r", "")).encode()
        await session.write_file(path, rough)
        self.assertIn("can be read but is not complete", await guard.observe())
        await session.write_file(path, b"ISO-10303-21; typed by hand")
        self.assertIn("put the last readable version back", await guard.observe())
        self.assertEqual(session.fs[path], rough)
        del session.fs[path]
        self.assertIn("readable version was put back", " ".join(await guard.settle()))
        self.assertEqual(session.fs[path], rough)
        await session.write_file(path, built())
        self.assertEqual(await guard.observe(), "")
        self.assertEqual(guard.best[path], built_bytes := session.fs[path])
        self.assertTrue(built_bytes)

    async def test_silent_changes_and_losses_are_seen(self):
        """`mv` and `cp -p` keep old dates, so the list of recent files does not show what they did."""
        session = FakeSession(instruction=self.TASK, files=self.files())
        path, good = "/app/submission/model.ifc", built()

        async def changed():
            return {p: len(session.fs[p]) for p in session.modified if p in session.fs}
        guard = Guard(session, [delivery.Item("submission/model.ifc", True)], [], self.TASK, changed)
        await session.write_file(path, good)
        self.assertEqual(await guard.observe(), "")
        session.modified.clear()
        session.fs[path] = b"old rubbish with its old date"
        self.assertIn("put the last valid version back", await guard.observe())
        self.assertEqual(session.fs[path], good)
        session.modified.clear()
        del session.fs[path]
        self.assertIn("was removed; HORUS put the last valid version back", await guard.observe())
        self.assertEqual(session.fs[path], good)
        self.assertEqual(guard.stats["restored"], 2)

    async def test_an_empty_model_does_not_replace_a_full_one(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        path, empty = "/app/submission/model.ifc", session.fs["/app/submission/model.ifc"]

        async def changed():
            return {p: len(session.fs[p]) for p in session.modified if p in session.fs}
        guard = Guard(session, [delivery.Item("submission/model.ifc", True)], [], self.TASK, changed)
        await session.write_file(path, built())
        await guard.observe()
        await session.write_file(path, empty)
        self.assertIn("without any object", await guard.observe())
        self.assertEqual(session.fs[path], built_now := guard.best[path])
        self.assertTrue(built_now)

    async def test_model_made_and_lost_in_one_command(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        path, good = "/app/submission/model.ifc", built()

        async def changed():
            return {p: len(session.fs[p]) for p in session.modified if p in session.fs and not p.startswith("/tmp")}
        for left in (None, b"ISO-10303-21; typed by hand"):
            guard = Guard(session, [delivery.Item("submission/model.ifc", True)], [], self.TASK, changed)
            guard.kept = bim.KEPT
            session.fs[bim.KEPT + "/model.ifc"] = good
            session.fs.pop(path, None)
            if left:
                await session.write_file(path, left)
            await guard.observe()
            await guard.settle()
            self.assertEqual(session.fs[path], good)

    async def test_an_incomplete_model_does_not_shrink(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        path = "/app/submission/model.ifc"

        async def changed():
            return {p: len(session.fs[p]) for p in session.modified if p in session.fs}
        token = ifc.REFERENCES.set((("example.ifc", built(lambda m, b: m.pset(b, "More", {"k": 1}))),))
        self.addCleanup(ifc.REFERENCES.reset, token)
        guard = Guard(session, [delivery.Item("submission/model.ifc", True)], [], self.TASK, changed)
        two = built(lambda m, b: m.add("IfcBuilding", "B2", m.site, footprint=SQUARE, height=3, storeys=[0]))
        for data in (two, built()):
            await session.write_file(path, data)
            self.assertIn("not complete", await guard.observe())
        self.assertIn("most objects", " ".join(await guard.settle()))
        self.assertEqual(session.fs[path], two)

    async def test_a_worker_that_outgrew_the_limit_starts_again(self):
        """Run 8 lost its last repair round to this, and the first stage had no answer to it at all."""
        session = FakeSession(instruction=self.TASK, files=self.files())
        path, real, calls = "/app/submission/model.ifc", harness.agent, []

        async def agent(session_, messages, tools, until, **options):
            if options.get("final"):
                calls.append([m["content"] for m in messages if m["role"] == "user"])
                if len(calls) == 1:
                    messages += [{"role": "assistant", "content": "a"}, {"role": "user", "content": "b"}]
                    raise harness.RequestTooLarge("too large")
            return await real(session_, messages, tools, until, **options)
        with mock.patch.object(harness, "agent", agent):
            final = await self.solve([step("plan"), step(calls=[("read_file", {"path": "docs/example.ifc"})]),
                                      step(calls=[("write_file", {"path": path, "content": built().decode()})]), step("Written."),
                                      step("PASS")], session=session)
        self.assertEqual(len(calls[1]), 2)
        self.assertIn("were taken out", calls[1][1])
        self.assertIn("submission/model.ifc: MISSING", calls[1][1])
        self.assertTrue(final.startswith("Written."), final)

    async def test_bash_finds_the_writer(self):
        session = FakeSession(instruction=self.TASK, files=self.files())
        good = built().decode()
        await self.solve([step("plan"), step(calls=[("read_file", {"path": "docs/example.ifc"})]), step(calls=[("bash", {"command": "echo 1"})]),
                          step(calls=[("write_file", {"path": "/app/submission/model.ifc", "content": good})]), step("Done."), step("PASS")],
                         session=session)
        self.assertIn("export PYTHONPATH=/tmp/horus_sphinx/scripts\necho 1", [c for c, _ in session.execs])


if __name__ == "__main__":
    unittest.main()
