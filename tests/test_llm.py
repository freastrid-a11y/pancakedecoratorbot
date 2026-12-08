"""Offline LLM/preview regressions. Run: python tests/test_llm.py"""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import pancake  # noqa: E402

SVG = {"s": "http://www.w3.org/2000/svg"}


def response(action="draw", **values):
    order = dict(action=action, birthday_name=None, text=None, icon=None,
                 style="rounded" if action == "draw" else None, message=None)
    order.update(values)
    return SimpleNamespace(text=json.dumps(order))


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        (self.folder / "prompt.txt").write_text(
            (ROOT / "prompt.txt").read_text(encoding="utf-8-sig"), encoding="utf-8")

    def run_orders(self, replies, *, batch=False, request="Just a heart.", model=None):
        argv = ["pancake.py"] + (["--test"] if batch else [])
        if model:
            argv += ["--model", model]
        output = io.StringIO()
        with patch.object(pancake, "__file__", str(self.folder / "pancake.py")), \
                patch.object(sys, "argv", argv), \
                patch.object(pancake, "getpass", return_value="test-key-do-not-publish"), \
                patch("builtins.input", return_value=request), \
                patch.object(pancake.genai, "Client") as client, \
                contextlib.redirect_stdout(output):
            generate = client.return_value.models.generate_content
            generate.side_effect = replies
            pancake.main()
        return output.getvalue(), generate

    def test_eight_orders_create_eight_svg_files(self):
        replies = [
            response(icon="heart"), response(icon="smiley"),
            response(text="BOB", icon="heart"),
            response(birthday_name="Ann-Marie", icon="heart"),
            response(text="Happy graduation, Bob!"), response(icon="smiley"),
            response("clarify", message="Which one icon would you like?"),
            response("unsupported", message="Would English lettering be acceptable?"),
        ]
        _, generate = self.run_orders(replies, batch=True)
        paths = sorted((self.folder / "previews").glob("*/*.svg"))
        self.assertEqual([p.name for p in paths], [f"{i:02d}.svg" for i in range(1, 9)])
        self.assertEqual(generate.call_count, 8)
        for call, request in zip(generate.call_args_list, pancake.TEST_REQUESTS):
            self.assertEqual(call.kwargs["contents"], request)
            config = call.kwargs["config"]
            self.assertEqual(config["response_mime_type"], "application/json")
            self.assertEqual(config["response_json_schema"], pancake.Order.model_json_schema())
        roots = [ET.parse(p).getroot() for p in paths]
        self.assertEqual([r.get("data-action") for r in roots],
                         ["draw"] * 6 + ["clarify", "unsupported"])
        for index, icon in ((0, "heart"), (1, "smiley"), (2, "heart"), (3, "heart"), (5, "smiley")):
            self.assertEqual(roots[index].find(".//s:g[@id='icon']", SVG).get("data-icon"), icon)
        for index in (0, 1, 5, 6, 7):
            self.assertIsNone(roots[index].find(".//s:g[@id='lettering']", SVG))
        for index, text in ((2, "BOB"), (3, "Happy birthday, Ann-Marie"), (4, "Happy graduation, Bob!")):
            self.assertEqual(roots[index].find(".//s:g[@id='lettering']", SVG).get("data-text"), text)
        for root in roots[6:]:
            self.assertIsNone(root.find(".//s:g[@id='decoration']", SVG))

    def test_archives_are_unique_and_latest_always_updates(self):
        self.run_orders([response(icon="heart")])
        self.run_orders([response("clarify", message="What text or icon?")])
        self.run_orders([RuntimeError("API unavailable")])
        archives = sorted((self.folder / "previews").glob("*/*.svg"))
        self.assertEqual(len(archives), 3)
        self.assertEqual({ET.parse(p).getroot().get("data-action") for p in archives},
                         {"draw", "clarify", "error"})
        self.assertEqual(ET.parse(self.folder / "pancake-preview.svg").getroot().get("data-action"), "error")
        self.assertEqual(list(self.folder.glob(".pancake-preview-*.svg")), [])

    def test_batch_continues_after_api_and_invalid_response_errors(self):
        replies = [RuntimeError("rejected test-key-do-not-publish"),
                   SimpleNamespace(text="not JSON"), SimpleNamespace(text=None),
                   response(), *[response(icon="heart") for _ in range(4)]]
        output, generate = self.run_orders(replies, batch=True)
        roots = [ET.parse(p).getroot() for p in sorted((self.folder / "previews").glob("*/*.svg"))]
        self.assertEqual(generate.call_count, 8)
        self.assertEqual([r.get("data-action") for r in roots], ["error"] * 4 + ["draw"] * 4)
        self.assertNotIn("test-key-do-not-publish", output)
        self.assertIn("[hidden]", output)

    def test_exact_wording_and_xml_characters_are_preserved(self):
        text = 'Go, MiA! <3 & "BOB"'
        order = pancake.Order.model_validate_json(response(text=text, birthday_name="Ignored", style="block").text)
        root = ET.fromstring(pancake.render_design(order))
        self.assertEqual(pancake.resolve_text(order), text)
        self.assertEqual(root.find(".//s:g[@id='lettering']", SVG).get("data-text"), text)
        self.assertEqual(root.find(".//s:g[@id='decoration']", SVG).get("data-style"), "block")

    def test_both_icons_support_both_styles(self):
        for icon in ("heart", "smiley"):
            for style in ("rounded", "block"):
                with self.subTest(icon=icon, style=style):
                    order = pancake.Order.model_validate_json(response(icon=icon, style=style).text)
                    root = ET.fromstring(pancake.render_design(order))
                    group = root.find(".//s:g[@id='icon']", SVG)
                    self.assertGreater(len(group), 0)
                    self.assertEqual(group.get("stroke-linejoin"), "round" if style == "rounded" else "miter")

    def test_model_override_is_forwarded(self):
        _, generate = self.run_orders([response(icon="heart")], model="project-model")
        self.assertEqual(generate.call_args.kwargs["model"], "project-model")


if __name__ == "__main__":
    unittest.main(verbosity=2)
