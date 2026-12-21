"""The token ruler of this branch, loaded from its own file so that both versions are measured alike."""
import importlib.util
import os
import sys

_spec = importlib.util.spec_from_file_location("sphinx_ruler", os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "sphinx", "governor.py"))
_module = importlib.util.module_from_spec(_spec)
sys.modules["sphinx_ruler"] = _module
_spec.loader.exec_module(_module)
estimate_prompt = _module.estimate_prompt
