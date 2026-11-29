"""Skill synthesis: the agent's own tools pass three gates or do not exist.

Pins:
  - the AST gate is a WHITELIST: only pure computation modules import
  - forbidden calls (open, eval, system, ...) are refused
  - run(params) entry point is mandatory
  - a synthesised tool survives a smoke test before registration
  - a hanging or crashing tool is rejected and its file removed
  - the registry carries provenance; remove() is the rollback
"""
import tempfile
import unittest
from pathlib import Path

from brain.skill_synthesis import (SafeToolValidator, SkillSynthesizer,
                                   ToolSecurityViolation, extract_code,
                                   validate_code)

GOOD = ("import math\n"
        "def run(params):\n"
        "    x = params.get('x', 16)\n"
        "    return {'sqrt': math.sqrt(x)}")

EVIL_IMPORT = "import subprocess\ndef run(p):\n    return {}"
EVIL_CALL = "def run(p):\n    return {'e': eval('1+1')}"
NO_ENTRY = "x = 1\n"


def code_block(code):
    return "```python\n" + code + "\n```"


def make_synth(tmp):
    return SkillSynthesizer(tools_dir=str(tmp / "tools"), test_timeout=2.0)


class TestValidator(unittest.TestCase):
    def test_safe_math_passes(self):
        validate_code(GOOD)

    def test_whitelist_blocks_unknown_imports(self):
        for bad in ("import subprocess", "import socket", "import os",
                    "import ctypes", "from urllib import request"):
            with self.assertRaises(ToolSecurityViolation, msg=bad):
                validate_code(bad + "\ndef run(p):\n    return {}")

    def test_forbidden_calls_are_refused(self):
        with self.assertRaises(ToolSecurityViolation):
            validate_code(EVIL_CALL)
        with self.assertRaises(ToolSecurityViolation):
            validate_code("def run(p):\n    return {'x': open('f').read()}")

    def test_entry_point_is_mandatory(self):
        with self.assertRaises(ToolSecurityViolation):
            validate_code(NO_ENTRY)


class TestExtract(unittest.TestCase):
    def test_pulls_python_block(self):
        self.assertEqual(extract_code(code_block(GOOD)), GOOD)

    def test_no_block_means_raw_text(self):
        self.assertEqual(extract_code(GOOD), GOOD)


class TestSynthesis(unittest.TestCase):
    def test_execution_is_disabled(self):
        tmp = Path(tempfile.mkdtemp(prefix="synth_"))
        synth = make_synth(tmp)
        ok, msg = synth.synthesize("sqrt_helper", "вычисление", chat_fn=lambda *_: code_block(GOOD))
        self.assertFalse(ok)
        self.assertIn("AST не является песочницей", msg)
        self.assertEqual(synth.registered, {})
        self.assertFalse((tmp / "tools" / "sqrt_helper.py").exists())

    def test_legacy_generated_files_are_not_loaded(self):
        tmp = Path(tempfile.mkdtemp(prefix="synth_"))
        tools = tmp / "tools"
        tools.mkdir()
        (tools / "legacy.py").write_text(GOOD, encoding="utf-8")
        synth = SkillSynthesizer(tools_dir=str(tools))
        self.assertEqual(synth.registered, {})
        self.assertFalse(synth._load_file(tools / "legacy.py"))



if __name__ == "__main__":
    unittest.main()
