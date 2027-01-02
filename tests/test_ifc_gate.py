"""Offline regression tests for the generic IFC/STEP delivery gate."""
import unittest

from ptah.deliverables import binary_integrity


HEADER = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition'),'2;1');
FILE_NAME('a.ifc','2026-01-01',(''),(''),'','','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
PROJECT = "#1=IFCPROJECT('0000000000000000000abc',$,'P',$,$,$,$,(#2),#3);"
REST = """#2=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#4,$);
#3=IFCUNITASSIGNMENT((#7));
#7=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);
#4=IFCAXIS2PLACEMENT3D(#5,$,$);
#5=IFCCARTESIANPOINT((0.,0.,0.));
"""
END = "ENDSEC;\nEND-ISO-10303-21;\n"


def check(body, header=HEADER):
    data = (header + body + END).encode()
    return binary_integrity("model.ifc", len(data), data)


class IfcGate(unittest.TestCase):
    def test_basic_valid_structure(self):
        self.assertEqual(check(PROJECT + "\n" + REST)["status"], "PASS")

    def test_comments_and_quoted_delimiters(self):
        body = PROJECT.replace("'P'", "'P; #900, (x) ''quote'''") + "\n/* #200; */\n" + REST
        self.assertEqual(check(body)["status"], "PASS")

    def test_invalid_hash_comment(self):
        verdict = check("# Example project\n" + PROJECT + "\n" + REST)
        self.assertEqual(verdict["status"], "FAIL")
        self.assertIn("invalid STEP entity record", " ".join(verdict["findings"]))

    def test_project_arity(self):
        self.assertEqual(check(PROJECT.replace(",$,$,$", ",$", 1) + "\n" + REST)["status"], "FAIL")

    def test_missing_project(self):
        self.assertEqual(check(REST)["status"], "FAIL")

    def test_bad_balance_and_empty_attributes(self):
        for body in (PROJECT.replace("(#2)", "(#2"), PROJECT.replace(",'P',", ",,")):
            with self.subTest(body=body):
                self.assertEqual(check(body + "\n" + REST)["status"], "FAIL")

    def test_multiple_records_per_line(self):
        self.assertEqual(check(PROJECT + REST.replace("\n", ""))["status"], "PASS")

    def test_reference_and_duplicate(self):
        for body in (PROJECT.replace("#2", "#999") + REST, PROJECT + REST.replace("#5=", "#1=")):
            self.assertEqual(check(body)["status"], "FAIL")

    def test_schema_and_trailing_garbage(self):
        self.assertEqual(check(PROJECT + REST, HEADER.replace("'IFC4'", "'FAKE'"))["status"], "FAIL")
        self.assertEqual(check(PROJECT + REST + "#9=IFCWALL($)")["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
