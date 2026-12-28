import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from revision import audit, header, register

HERE = Path(__file__).parent
SYNTH = HERE / "synthetic"
REGISTER = SYNTH / "register.csv"
CURRENT = SYNTH / "current.nc"


class RevisionTests(unittest.TestCase):
    def test_match_superseded_and_withdrawn_have_distinct_results(self):
        result = audit(REGISTER, [CURRENT, SYNTH / "stale.nc", SYNTH / "withdrawn.nc"])
        self.assertEqual(result["counts"], {"match": 1, "superseded": 1, "withdrawn": 1})
        observed = result["programs"][1]
        self.assertEqual(observed["actual"]["revision"], "A09")
        self.assertEqual(observed["expected"]["revision"], "A10")
        self.assertEqual(len(observed["program_sha256"]), 64)
        self.assertIsNone(result["programs"][2]["expected"])

    def test_unknown_revisions_and_drawing_ids_hold_and_batch_continues(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            unknown, wrong, absent = (root / (x + ".nc") for x in ("unknown", "wrong", "absent"))
            unknown.write_bytes(CURRENT.read_bytes().replace(b"A10", b"A11"))
            wrong.write_bytes(CURRENT.read_bytes().replace(b"DRW-184", b"DRW-018"))
            result = audit(REGISTER, [unknown, wrong, absent, CURRENT])
        self.assertEqual([x["status"] for x in result["programs"]],
                         ["unregistered_revision", "drawing_mismatch", "unreadable", "match"])

    def test_repeat_malformed_or_body_only_tags_do_not_certify(self):
        val = CURRENT.read_bytes()
        for broken in (
            val.replace(b"(REV=A10)", b"(REV=A10)\n(REV=A10)"),
            val.replace(b"(REV=A10)", b"(REV=A10 extra)"),
            val.replace(b"(REV=A10)\nM30", b"M30\n(REV=A10)"),
            val.replace(b"(REV=A10)", b"(NOTE) G00 (NOTE)\n(REV=A10)"),
            b"\n" * 40 + val,
        ):
            with self.assertRaises(ValueError):
                header(broken)

    def test_registry_rejects_ambiguous_or_duplicate_releases(self):
        raw = REGISTER.read_bytes()
        with self.assertRaisesRegex(ValueError, "more than one release"):
            register(raw + b"WING-BRACKET,DRW-185,A1,released\n")
        with self.assertRaisesRegex(ValueError, "duplicate release"):
            register(raw + b"WING-BRACKET,DRW-184,A10,withdrawn\n")

    def test_revision_tokens_are_opaque(self):
        current, _ = register(b"part,drawing,revision,status\nP,D,A2,released\nP,D,A10,superseded\n")
        self.assertEqual(current["P"]["revision"], "A2")

    def test_cli_machine_readable_hold_results(self):
        run = subprocess.run([sys.executable, "revision.py", "synthetic/register.csv",
                              "synthetic/current.nc", "synthetic/stale.nc"],
                             cwd=HERE, capture_output=True, check=False)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["hold"], ["synthetic/stale.nc"])
