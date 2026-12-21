"""A small, valid package with the members of the synthetic brief."""
import io
import zipfile

from openpyxl import Workbook
from task_shape import MEMBERS

DXF = b"0\nSECTION\n2\nENTITIES\n0\nLINE\n8\nPipe\n0\nENDSEC\n0\nEOF\n"
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n%%EOF\n"


def xlsx() -> bytes:
    wb, out = Workbook(), io.BytesIO()
    wb.active["A1"] = "item_id"
    wb.active["A2"] = 3.5
    wb.save(out)
    return out.getvalue()


def package(skip=(), **replace) -> bytes:
    """`skip`: member names left out; `replace`: name with "__" for the dot -> other content."""
    content = {MEMBERS[0]: xlsx(), MEMBERS[1]: DXF, MEMBERS[2]: xlsx(), MEMBERS[3]: PDF, MEMBERS[4]: b"# Notes\nh = 31.4 m\n"}
    content.update({k.replace("__", "."): v for k, v in replace.items()})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in content.items():
            if name not in skip:
                z.writestr(name, data)
    return out.getvalue()
