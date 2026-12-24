import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from romextractor import preservation as P  # noqa: E402


def row(**kw):
    base = {"name": "Game (USA)", "system_name": "Nintendo - NES", "kind": "rom", "status": "verified", "size": 4,
            "crc32": "b63f8d86", "md5": "x", "sha1": "y", "sources": ["a.iso › g.nes"], "changes": [], "limitations": [],
            "notes": [], "path": None, "db": "No-Intro: Nintendo - NES", "as_found": None, "also_as_found": []}
    base.update(kw)
    return base


class Status(unittest.TestCase):
    def test_every_status_has_a_label_and_meaning(self):
        for k, (label, meaning) in P.STATUSES.items():
            self.assertTrue(label and meaning, k)

    def test_exact(self):
        self.assertEqual(P.status_of(row()), "exact")

    def test_fixed_when_changed_or_original_kept(self):
        self.assertEqual(P.status_of(row(changes=["Header rebuilt"])), "fixed")
        self.assertEqual(P.status_of(row(as_found={"sha1": "z"})), "fixed")

    def test_reconstructed_name_only_and_unverified(self):
        self.assertEqual(P.status_of(row(changes=["Rebuilt: lock-on"])), "reconstructed")
        self.assertEqual(P.status_of(row(changes=["Converted: from QD"])), "reconstructed")
        self.assertEqual(P.status_of(row(status="bios", notes=["Identified by file name and size, not by hash"])), "name-only")
        self.assertEqual(P.status_of(row(status="unverified")), "unverified")
        self.assertEqual(P.status_of(row(status="unverified", limitations=["Separate sound data is missing"])), "differences")
        self.assertEqual(P.status_of(row(status="unverified", changes=["Kept as found. Matches X if padded"])), "differences")


class Manifest(unittest.TestCase):
    def make(self, d):
        a = os.path.join(d, "NES"); os.makedirs(a)
        open(os.path.join(a, "Game (USA).nes"), "wb").write(b"abcd")
        open(os.path.join(a, "Odd.nes"), "wb").write(b"zz")
        import hashlib
        h = lambda b: hashlib.sha1(b).hexdigest()
        report = {"generated": "2026-12-24 12:00:00", "complete": True, "databases": ["No-Intro (1)"], "problems": [],
                  "results": [row(path=os.path.join(a, "Game (USA).nes"), sha1=h(b"abcd"), md5="m", crc32="11111111"),
                              row(name="Odd", status="unverified", db=None, size=2, path=os.path.join(a, "Odd.nes"),
                                  sha1=h(b"zz"), md5="m2", crc32="22222222"),
                              row(name="Preview only", path=None)]}
        return report

    def test_manifest_contents_and_files(self):
        with tempfile.TemporaryDirectory() as d:
            m = P.build_manifest(self.make(d), d, "0.0.20 (alpha)", {})
            self.assertEqual(len(m["files"]), 2)             # the unsaved row is not listed
            self.assertEqual(m["counts"], {"exact": 1, "unverified": 1})
            self.assertEqual(m["files"][0]["path"], os.path.join("NES", "Game (USA).nes"))
            self.assertIn("Unverified", P.manifest_text(m))
            self.assertIn("<rom name=", P.sidecar_dat(m))
            self.assertEqual(P.unmatched_csv(m).count("\n"), 2)  # header and the one unverified file
            wrote = {}
            P.write_all(d, m, lambda path, data: wrote.update({os.path.basename(path): data}))
            self.assertEqual(set(wrote), {P.MANIFEST, P.MANIFEST_TEXT, P.SIDECAR_DAT, P.UNMATCHED})

    def test_untested_module_is_noted(self):
        with tempfile.TemporaryDirectory() as d:
            rep = self.make(d)
            rep["results"][0]["module"] = "some-module"
            m = P.build_manifest(rep, d, "v", {"some-module": "untested"})
            self.assertIn("not been checked against a real copy", P.manifest_text(m))

    def test_verify_detects_change_missing_and_extra(self):
        with tempfile.TemporaryDirectory() as d:
            m = P.build_manifest(self.make(d), d, "v", {})
            P.write_all(d, m, lambda path, data: open(path, "wb").write(data))
            self.assertEqual(len(P.verify(d)["ok"]), 2)
            open(os.path.join(d, "NES", "Odd.nes"), "wb").write(b"changed")
            os.remove(os.path.join(d, "NES", "Game (USA).nes"))
            open(os.path.join(d, "NES", "New.nes"), "wb").write(b"1")
            r = P.verify(d)
            self.assertEqual(r["changed"], [os.path.join("NES", "Odd.nes")])
            self.assertEqual(r["missing"], [os.path.join("NES", "Game (USA).nes")])
            self.assertEqual(r["extra"], [os.path.join("NES", "New.nes")])


if __name__ == "__main__":
    unittest.main()
