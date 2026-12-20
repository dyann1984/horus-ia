"""ANUBIS: experimental document, drawing, spreadsheet, IFC, package and MCP capabilities for HORUS.

Everything here is standard-library Python (pypdf is used for PDFs only when it is installed), so it runs in the
official serve container (2 CPU / 4 GB) with nothing added to requirements.txt. The tools are off unless the
environment sets HORUS_ANUBIS=1: with the flag unset HORUS behaves exactly as before.

Modules
- formula: a small, safe evaluator for spreadsheet formulas (no eval, no names outside a fixed list).
- ooxml: read .docx (paragraphs, headings, tables) and .xlsx (cells, formulas, cached values, formula audit);
  write .xlsx with a cached value for every formula it can evaluate.
- pdf: text of a PDF (pypdf when present, else a bounded reader of text-showing operators).
- drawings: DXF (layers, entities, texts, dimensions, extents, units), SVG (texts, shapes, size) and raster
  headers (PNG/JPEG/GIF/BMP size) of plans and diagrams; images can be shown to a vision model.
- ifc: build an IFC4 STEP file (project, site, building, storeys, walls/slabs/beams/columns with geometry)
  and validate one (envelope, references, GlobalIds, spatial structure).
- package: a ZIP of deliverables with a SHA-256 manifest, safe member paths and a gate check.
- mcpx: nested JSON-schema validation, saved binary results and resource reading for MCP servers.
- tools: the function tools the model sees, and their dispatch.
"""
from __future__ import annotations

import os

FLAG = "HORUS_ANUBIS"
VISION_FLAG = "HORUS_VISION"


def enabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in ("1", "true", "yes", "on")


def vision() -> bool:
    return os.environ.get(VISION_FLAG, "").strip().lower() in ("1", "true", "yes", "on")
