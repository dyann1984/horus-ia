"""HORUS ADAPTIVE CORE triage."""
import unittest

from horus_router import ALWAYS, ORDER, triage


class TestTriage(unittest.TestCase):
    def test_default_is_minimal(self):
        t = triage("hello")
        self.assertEqual(t.active, ALWAYS)
        self.assertEqual(t.tier, "SIMPLE")

    def test_order_and_always_present(self):
        t = triage("Size the feeder cable for voltage drop and estimate its cost.")
        self.assertEqual(list(t.active), sorted(t.active, key=ORDER.index))
        for r in ALWAYS:
            self.assertIn(r, t.active)
        self.assertIn("TESLA", t.active)
        self.assertIn("MIDAS", t.active)

    def test_file_signals(self):
        t = triage("Prepare the deliverable.", [(10, "./a/model.ifc"), (5, "./spec.pdf"), (4, "./prices.xlsx")])
        for r in ("DAEDALUS", "THOTH", "MIDAS"):
            self.assertIn(r, t.active)

    def test_mcp_signals(self):
        t = triage("Do the task.", mcp_tools=["get_sheet_range", "read_email"])
        self.assertIn("MIDAS", t.active)
        self.assertIn("THOTH", t.active)

    def test_stray_code_word_does_not_wake_themis(self):
        self.assertNotIn("THEMIS", triage("Write the code in Python.").active)
        self.assertIn("THEMIS", triage("Check compliance with ASCE requirements for the beam.").active)

    def test_oracle_needs_objective_and_work(self):
        self.assertIn("ORACLE", triage("Minimize the cost of the cable schedule.").active)
        self.assertNotIn("ORACLE", triage("Size the cable.").active)
        self.assertNotIn("ORACLE", triage("Minimize.").active)

    def test_specialist_cap_by_tier(self):
        simple = triage("Check the beam.")
        self.assertEqual([r for r in simple.active if r in ("IMHOTEP", "ATLAS", "TESLA", "VULCAN")], ["ATLAS"])
        wide = triage("structural beam column seismic diaphragm; electrical feeder cable voltage; "
                      "mechanical cooling pump piping; civil foundation settlement soil " * 3,
                      [(1, f"./f{i}.pdf") for i in range(50)], ["read_doc"])
        domain = [r for r in wide.active if r in ("IMHOTEP", "ATLAS", "TESLA", "VULCAN")]
        self.assertEqual(wide.tier, "COMPLEX")
        self.assertLessEqual(len(domain), 3)

    def test_secondary_discipline_needs_clear_evidence(self):
        t = triage("Check the steel beam, column and connection; note the cable tray.")
        self.assertIn("ATLAS", t.active)
        self.assertNotIn("TESLA", t.active)

    def test_brief_only_for_active_roles(self):
        t = triage("Check the beam.")
        self.assertIn("ATLAS", t.brief())
        self.assertNotIn("TESLA", t.brief())
        self.assertEqual(t.brief(("AEGIS",)).count("\n"), 0)

    def test_deterministic(self):
        args = ("Estimate the life cycle cost of the chiller replacement.", [(3, "./a.xlsx")])
        self.assertEqual(triage(*args), triage(*args))


if __name__ == "__main__":
    unittest.main()
