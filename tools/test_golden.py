"""Synthetic tests for tools/golden.py (plan 0059 Phase 1): python3 -I tools/test_golden.py

No game file is read. The committed sample set (docs/formats/golden/sample-v1.jsonl) is parsed and checked against
itself, and against a copy with one altered field (which must fail, naming that field).
  - canonical JSON and digests: key order does not matter, a changed value does;
  - field patterns: every committed field name matches FIELDS, an unknown one does not;
  - drop_case on a synthetic TCR .. TCEND call;
  - check: a set passes against itself, fails on one altered field, on a missing case, and reports quirk ids;
  - header version is enforced; sample and merge keep the header.
"""
import collections
import copy
import json
import os
import re
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import golden  # noqa: E402

SAMPLE = os.path.join(os.path.dirname(HERE), "docs", "formats", "golden", "sample-v1.jsonl")
SAMPLE_V2 = os.path.join(os.path.dirname(HERE), "docs", "formats", "golden", "sample-v2.jsonl")


class NS:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def write(path, header, cases):
    golden.write_set(path, header, cases)


def mini():
    h = {"golden": "trace", "version": 1, "set": "t", "scope": "world,drops", "game_exe_sha256": None,
         "tables_digest": None}
    c = [{"id": "a", "kind": "predicted", "type": "world", "inputs": {}, "quirks": ["Q-1"],
          "expected": {"chain.A1.map_seed": 5, "chain.B2.level_seed.57": "00000001:0000029a"}},
         {"id": "b", "kind": "observed", "type": "drop", "inputs": {}, "quirks": [],
          "expected": {"chain.G1.count": 1, "chain.G1.pick": [[160, 3]]}}]
    return h, c


class Digests(unittest.TestCase):
    def test_canon(self):
        self.assertEqual(golden.canon({"b": 1, "a": [1, 2]}), '{"a":[1,2],"b":1}')
        self.assertEqual(golden.value_digest({"a": 1, "b": 2}), golden.value_digest({"b": 2, "a": 1}))
        self.assertNotEqual(golden.value_digest({"a": 1}), golden.value_digest({"a": 2}))

    def test_set_digest_order_free(self):
        h, c = mini()
        self.assertEqual(golden.set_digest(h, c), golden.set_digest(h, list(reversed(c))))
        c2 = copy.deepcopy(c)
        c2[0]["expected"]["chain.A1.map_seed"] = 6
        self.assertNotEqual(golden.set_digest(h, c), golden.set_digest(h, c2))
        h2 = dict(h, version=2)
        self.assertNotEqual(golden.set_digest(h, c), golden.set_digest(h2, c))


class Patterns(unittest.TestCase):
    def test_patterns(self):
        self.assertEqual(golden.pattern("chain.B2.level_seed.57"), "chain.B2.level_seed.N")
        self.assertEqual(golden.pattern("chain.G1.count"), "chain.G1.count")
        self.assertIsNone(golden.pattern("chain.B2.level_seed.x"))
        self.assertIsNone(golden.pattern("chain.Z9.nothing"))

    def test_sample_fields_registered(self):
        h, cases = golden.read_set(SAMPLE)
        self.assertEqual(h["version"], 1)
        self.assertGreaterEqual(len(cases), 20)
        self.assertEqual({c["kind"] for c in cases}, {"observed", "predicted"})
        for c in cases:
            self.assertIn(c["kind"], golden.KINDS)
            self.assertEqual(c["quirks"], [])
            for f in c["expected"]:
                self.assertIsNotNone(golden.pattern(f), f)
            if c["kind"] == "observed":
                self.assertIn("log", c["source"])


class DropCase(unittest.TestCase):
    def test_drop_case(self):
        tcr = {"stype": "1", "sclass": "374", "seed": "00000001:0000029a", "tc": "517", "fq": "0", "ilvl": "15",
               "nonodrop": "0", "max": "0", "g6a": "3", "diff": "0", "exp": "1", "gseed": "00000002:00000003",
               "mflags": "00", "suid": "0", "ktype": "0", "kclass": "1"}
        call = [("TCR", tcr), ("_DROP", None), ("_CTX", []), ("PLAYERS", {"players": "2"}),
                ("NDP", {"ndp": "100", "total": "60"}), ("PICK", {"range": "160", "roll": "56", "seed": "x"}),
                ("SEL", {"i": "2"}), ("SUB", {"tc": "203"}), ("QOUT", {"q": "2"}),
                ("CPRE", {"item": "526", "q": "2", "uidx": "0"}), ("TCEND", {"count": "1", "seed": "00000009:0000000a"})]
        c = golden.drop_case(call, 7, {"log": "x.log"})
        self.assertEqual(c["id"], "drop:o:x.log:7")
        self.assertEqual(c["inputs"]["players"], 2)
        self.assertEqual(c["inputs"]["monster_flags"], "00")
        e = c["expected"]
        self.assertEqual((e["chain.G1.nodrop"], e["chain.G1.pick"], e["chain.G1.select"], e["chain.G1.subtc"]),
                         ([[100, 60]], [[160, 56]], [2], [203]))
        self.assertEqual((e["chain.G1.item"], e["chain.G1.count"], e["chain.G1.end_seed"]),
                         ([[526, 2, 0]], 1, "00000009:0000000a"))
        for f in e:
            self.assertIsNotNone(golden.pattern(f))

    def test_drop_case_magic_find(self):
        tcr = {"stype": "1", "sclass": "374", "seed": "00000001:0000029a", "tc": "517", "fq": "0", "ilvl": "15",
               "diff": "0", "exp": "1"}
        end = ("TCEND", {"count": "0", "seed": "00000009:0000000a"})
        def call(*mid):
            return [("TCR", tcr), ("_DROP", None), ("_CTX", [])] + list(mid) + [end]
        grp = [("QIN", {}), ("QKMF", {"kmf": "0", "ktype": "1", "kclass": "271"}), ("QOWN", {}), ("QOMF", {"omf": "40"}),
               ("QMF", {"mf": "40"}), ("QOUT", {"q": "2"})]
        c = golden.drop_case(call(*grp, *grp), 0, {"log": "x.log"})
        self.assertEqual((c["inputs"]["killer_mf"], c["inputs"]["owner_mf"]), (0, 40))
        c = golden.drop_case(call(("QIN", {}), ("QMF", {"mf": "0"}), ("QOUT", {"q": "2"})), 0, {"log": "x.log"})
        self.assertNotIn("killer_mf", c["inputs"])
        self.assertNotIn("owner_mf", c["inputs"])
        bad = [g if g[0] != "QMF" else ("QMF", {"mf": "41"}) for g in grp]
        with self.assertRaises(ValueError):
            golden.drop_case(call(*bad), 0, {"log": "x.log"})
        other = [g if g[0] != "QKMF" else ("QKMF", {"kmf": "1"}) for g in grp]
        with self.assertRaises(ValueError):
            golden.drop_case(call(*grp, *other), 0, {"log": "x.log"})


class Check(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = lambda n: os.path.join(self.d.name, n)

    def tearDown(self):
        self.d.cleanup()

    def run_check(self, setp, cand, **kw):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = golden.cmd_check(NS(set=setp, candidate=cand, fields=kw.get("fields"), limit=20))
        return rc, buf.getvalue()

    def test_self_pass_and_altered_fail(self):
        h, c = mini()
        write(self.p("s"), h, c)
        self.assertEqual(self.run_check(self.p("s"), self.p("s"))[0], 0)
        c2 = copy.deepcopy(c)
        c2[1]["expected"]["chain.G1.pick"] = [[160, 4]]
        write(self.p("c"), h, c2)
        rc, out = self.run_check(self.p("s"), self.p("c"))
        self.assertEqual(rc, 1)
        self.assertIn("chain.G1.pick", out)
        self.assertIn("MISMATCH b [observed]", out)
        self.assertEqual(self.run_check(self.p("s"), self.p("c"), fields="chain.A1")[0], 0)

    def test_outputs_form_missing_field_missing_case_quirks(self):
        h, c = mini()
        write(self.p("s"), h, c)
        with open(self.p("c"), "w") as fh:
            fh.write(json.dumps({"id": "a", "outputs": {"chain.A1.map_seed": 6}}) + "\n")
            fh.write(json.dumps({"id": "b", "outputs": {"chain.G1.count": 1, "chain.G1.pick": [[160, 3]]}}) + "\n")
        rc, out = self.run_check(self.p("s"), self.p("c"))
        self.assertEqual(rc, 1)
        self.assertIn("<missing>", out)
        self.assertIn("quirks Q-1", out)
        with open(self.p("c2"), "w") as fh:
            fh.write(json.dumps({"id": "b", "outputs": c[1]["expected"]}) + "\n")
        rc, out = self.run_check(self.p("s"), self.p("c2"))
        self.assertEqual(rc, 1)
        self.assertIn("MISSING 1", out)

    def test_sample_self_and_altered(self):
        self.assertEqual(self.run_check(SAMPLE, SAMPLE)[0], 0)
        h, cases = golden.read_set(SAMPLE)
        o = next(c for c in cases if c["type"] == "drop")
        o["expected"]["chain.G1.count"] += 1
        write(self.p("alt"), h, cases)
        rc, out = self.run_check(SAMPLE, self.p("alt"))
        self.assertEqual(rc, 1)
        self.assertIn("chain.G1.count", out)

    def test_sample_maze_first_room_seed_is_b1(self):
        """A maze case's first_room_seed is B1's seed (drlg/maze B1: Init(window_seed.low), one Step), written before any growth
        step; every maze case of the sample must hold it (plan 0064 S4 row 2)."""
        m32 = 0xFFFFFFFF
        _h, cases = golden.read_set(SAMPLE)
        mz = [c for c in cases if c["type"] == "drlg" and c["inputs"]["generator"] == "maze"]
        self.assertTrue(mz)
        for c in mz:
            lo = int(c["inputs"]["window_seed"].split(":")[0], 16)
            v = lo * 0x6AC690C5 + 666
            self.assertEqual(c["inputs"]["first_room_seed"], "%08x:%08x" % (v & m32, (v >> 32) & m32), c["id"])
            self.assertNotIn("difficulty", c["inputs"])

    def test_version_enforced(self):
        h, c = mini()
        write(self.p("v"), dict(h, version=2), c)
        with self.assertRaises(SystemExit):
            golden.read_set(self.p("v"))
        with open(self.p("n"), "w") as fh:
            fh.write(json.dumps({"id": "a"}) + "\n")
        with self.assertRaises(SystemExit):
            golden.read_set(self.p("n"))

    def test_sample_and_merge(self):
        h, cases = golden.read_set(SAMPLE)
        golden.cmd_sample(NS(set=SAMPLE, out=self.p("s1"), worlds=2, drops=3, drlg=0))
        h1, c1 = golden.read_set(self.p("s1"))
        self.assertEqual(h1, h)
        self.assertEqual(len(c1), 5)
        golden.cmd_merge(NS(sets=[self.p("s1"), SAMPLE], out=self.p("m"), name="m"))
        hm, cm = golden.read_set(self.p("m"))
        self.assertEqual(len(cm), len(cases))
        self.assertEqual(hm["set"], "m")


def drlg_case(i, gen, lvl):
    f = "drlg.%s." % gen
    ex = {f + "seed_after": "00000001:0000029a", f + "rooms_digest": "ab" * 32, f + "room_count": 3}
    return {"id": i, "kind": "observed", "type": "drlg", "source": {"log": "x.log"}, "quirks": [],
            "inputs": {"generator": gen, "level": lvl, "map_seed": 5, "window_seed": "00000001:0000029a"},
            "expected": ex}


class Drlg(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def p(self, n):
        return os.path.join(self.d, n)

    def test_scope(self):
        h, c = mini()
        self.assertEqual(golden.scope_of(c), "world,drops")
        self.assertEqual(golden.scope_of(c + [drlg_case("m", "maze", 8)]), "world,drops,drlg")
        self.assertEqual(golden.scope_of([drlg_case("m", "maze", 8)]), "drlg")
        self.assertEqual(golden.scope_of([drlg_case("m", "maze", 8)], "world,drops"), "world,drops,drlg")

    def test_patterns_and_check(self):
        for f in ("drlg.outdoor.seed_after", "drlg.outdoor.presets_digest", "drlg.maze.room_count"):
            self.assertEqual(golden.pattern(f), f)
        h, c = mini()
        c += [drlg_case("m", "maze", 8), drlg_case("o", "outdoor", 41)]
        c[3]["expected"] = {k.replace("maze", "outdoor"): v for k, v in c[3]["expected"].items()}
        h["scope"] = golden.scope_of(c)
        write(self.p("s"), h, c)
        self.assertEqual(golden.main(["x", "check", self.p("s"), self.p("s")]), 0)
        c2 = copy.deepcopy(c)
        c2[2]["expected"]["drlg.maze.room_count"] = 4
        write(self.p("alt"), h, c2)
        self.assertEqual(golden.main(["x", "check", self.p("s"), self.p("alt")]), 1)

    def test_merge_unions_scope_and_coverage(self):
        h, c = mini()
        write(self.p("a"), h, c)
        write(self.p("b"), dict(h, scope="drlg"), [drlg_case("m", "maze", 8)])
        golden.cmd_merge(NS(sets=[self.p("a"), self.p("b")], out=self.p("m"), name="v"))
        hm, cm = golden.read_set(self.p("m"))
        self.assertEqual(hm["scope"], "world,drops,drlg")
        self.assertEqual(len(cm), 3)
        self.assertEqual(golden.main(["x", "coverage", self.p("m")]), 0)

    def test_sample_keeps_drlg(self):
        h, c = mini()
        c += [drlg_case("m%d" % i, "maze", i) for i in range(5)] + [drlg_case("o%d" % i, "outdoor", 40 + i) for i in range(2)]
        c[1]["inputs"] = {"difficulty": 0, "expansion": 1}
        c[1]["expected"]["chain.G1.subtc"] = []
        write(self.p("a"), dict(h, scope=golden.scope_of(c)), c)
        golden.cmd_sample(NS(set=self.p("a"), out=self.p("s"), worlds=1, drops=1, drlg=3))
        _h, cs = golden.read_set(self.p("s"))
        self.assertEqual(sorted(x["type"] for x in cs), ["drlg", "drlg", "drlg", "drop", "world"])
        # both generators are sampled: 2 outdoor, 1 maze for an odd n
        self.assertEqual(sorted(x["inputs"]["generator"] for x in cs if x["type"] == "drlg"), ["maze", "outdoor", "outdoor"])

    def test_drop_case_without_game_seed(self):
        call = [("TCR", dict(tc="470", ilvl="84", seed="1:2", diff="2", exp="1", stype="1", sclass="453", mflags="10")),
                ("TCEND", dict(count="0", seed="1:2"))]
        c = golden.drop_case(call, 0, {"log": "x.log"})
        self.assertNotIn("game_seed", c["inputs"])
        self.assertEqual(c["expected"]["chain.G1.count"], 0)


class StubCombatTables:
    hp_pct = [100, 100, 150, 200, 250, 300, 350, 400, 450]
    rows = [
        {"off": 0x08, "res": 36, "max": -1, "pierce": -1, "absp": -1, "absf": -1, "slot": 0, "mononly": 0, "scaled": 1},
        {"off": 0x10, "res": 39, "max": 40, "pierce": 333, "absp": 142, "absf": 143, "slot": 1, "mononly": 0, "scaled": 1},
        {"off": 0x14, "res": 39, "max": 40, "pierce": 333, "absp": 142, "absf": 143, "slot": 1, "mononly": 0, "scaled": 0},
        {"off": 0x1C, "res": 41, "max": 42, "pierce": 334, "absp": 144, "absf": 145, "slot": 1, "mononly": 0, "scaled": 1},
        {"off": 0x20, "res": 37, "max": 38, "pierce": 358, "absp": 146, "absf": 147, "slot": 1, "mononly": 0, "scaled": 1},
        {"off": 0x24, "res": 43, "max": 44, "pierce": 335, "absp": 148, "absf": 149, "slot": 1, "mononly": 0, "scaled": 1},
        {"off": 0x28, "res": 45, "max": 46, "pierce": 336, "absp": -1, "absf": -1, "slot": 1, "mononly": 0, "scaled": 0},
    ]

    def m8(self, cls, off):
        return 1 if off in (0xAC, 0xAF, 0xB2) else 0

    def boss(self, cls):
        return False

    def primeevil(self, cls):
        return False

    def demon(self, cls):
        return False

    def undead(self, cls):
        return False

    def drain(self, cls, d):
        return 100

    def crit(self, cls):
        return 0

    def coldeffect(self, cls, d):
        return -50

    def el(self, cls, e, d):
        return {"mode": 4, "type": 1, "pct": 80} if e == 0 else {"mode": 0, "type": 0, "pct": 0}

    def dl32(self, d, off):
        return 0

    def tohitfactor(self, cls):
        return 20

    def blockfactor(self, cls):
        return 20

    def weapon(self, cls):
        return {"sb": 100, "db": 0, "type": 1}

    def blunt(self, wcls):
        return False

    def missile_kb(self, mrec):
        return 50 if mrec == 7 else 0


class StubAiTables:
    def __init__(self):
        import ai_model_check as amc
        self.ai_tbl = [(0, 0, 0, 0)] * 148
        self.st_tbl = [(0, 0, 0, 0)] * 18
        self.ai_tbl[13] = (0, 0, 0x005F1440, 0)         # hand_shaman (first-only)
        r15_th = amc.MODELS["R15"][0]
        self.ai_tbl[15] = (0, 0, r15_th, 0)             # R15 SandMaggot (catalogue block + UseSkill)
        self.ths = collections.defaultdict(list, {r15_th: ["R15"]})
        aip = bytearray(48)
        struct.pack_into("<hhh", aip, 12, 90, 90, 90)   # aip3 (index 2) = 90
        struct.pack_into("<hhh", aip, 24, 15, 15, 15)   # aip5 (index 4) = 15
        self._aip = bytes(aip).hex()
        sk = bytearray(24)
        struct.pack_into("<8h8B", sk, 0, 64, -1, -1, -1, -1, -1, -1, -1, 14, 0, 0, 0, 0, 0, 0, 0)
        self._sk = bytes(sk).hex()

    def think_addr(self, ai_row, state, alt):
        r = self.st_tbl[state] if state > 0 else self.ai_tbl[ai_row]
        return r[3 if alt else 2]

    def aip_hex(self, cls):
        return self._aip

    def sk_hex(self, cls):
        return self._sk

    def ms_count(self):
        return 734


class V2Events(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = lambda n: os.path.join(self.d.name, n)

    def tearDown(self):
        self.d.cleanup()

    def _audit_v2_case(self, c):
        rx_seed = re.compile(r"^[0-9a-f]{8}:[0-9a-f]{8}$")
        rx_sha = re.compile(r"^[0-9a-f]{64}$")
        allowed_str = {"mas", "melee", "missile", "first", "block", "town", "pack", "maze"}

        def audit(obj):
            if isinstance(obj, dict):
                for v in obj.values():
                    audit(v)
            elif isinstance(obj, list):
                for v in obj:
                    audit(v)
            elif isinstance(obj, str):
                self.assertTrue(rx_seed.match(obj) or rx_sha.match(obj) or obj in allowed_str, obj)
            elif isinstance(obj, int):
                self.assertFalse(0x00400000 <= obj <= 0x009B9FFF, hex(obj))

        def check_tagged(enc):
            if isinstance(enc, list) and len(enc) == 2 and enc[0] in (0, 1, 2) and isinstance(enc[1], int):
                if enc[0] == 0:
                    u = enc[1] & 0xFFFFFFFF
                    self.assertFalse((0x00200000 <= u <= 0x7FFFFFFF) or u == 0xDEADDEAD, hex(u))

        audit(c["inputs"])
        audit(c["expected"])
        if c["type"] == "ai":
            inp = c["inputs"]
            for w in inp.get("param_head") or ():
                check_tagged(w)
            for w in (inp.get("ctl_words") or {}).values():
                check_tagged(w)
            for rv in (inp.get("rev_words") or {}).values():
                if isinstance(rv, list) and rv and isinstance(rv[0], list):
                    for w in rv:
                        check_tagged(w)
                else:
                    check_tagged(rv)
            for orc in inp.get("oracles") or ():
                check_tagged(orc[0])
                for words in (orc[4] or {}).values():
                    for w in words:
                        check_tagged(w)

    def test_sample_v2_fields_audit_and_check(self):
        h, cases = golden.read_set(SAMPLE_V2)
        self.assertEqual(h["version"], 1)
        self.assertEqual(h["scope"], "combat,ai,frame")
        self.assertEqual(len(cases), 24)
        self.assertEqual({c["kind"] for c in cases}, {"observed"})
        self.assertEqual({c["type"] for c in cases}, {"combat", "ai", "frame"})
        v2_fields = {f for f in golden.FIELDS if f.startswith(("combat.", "ai.", "frame."))}
        seen_fields = {f for c in cases for f in c["expected"]}
        self.assertEqual(v2_fields - seen_fields, set())

        for c in cases:
            self.assertEqual(c["quirks"], [])
            self.assertIn("log", c["source"])
            self.assertTrue(c["source"].get("run", "").startswith("run:"), c["id"])
            for f in c["expected"]:
                self.assertIsNotNone(golden.pattern(f), f)
            self._audit_v2_case(c)

        # Negative controls: planted Win32 stack pointer (0x0026F7CC) or SMemAlloc fill (0xDEADDEAD) in [0, val] fails.
        ai_blk = copy.deepcopy(next(c for c in cases if c["type"] == "ai" and c["inputs"]["mode"] == "block"))
        ai_blk["inputs"]["oracles"][0][4] = {"0": [[0, 0x0026F7CC]]}
        with self.assertRaises(AssertionError):
            self._audit_v2_case(ai_blk)
        ai_ph = copy.deepcopy(next(c for c in cases if c["type"] == "ai"))
        ai_ph["inputs"]["param_head"] = [[0, 0xDEADDEAD]] + [[0, 0]] * 6
        with self.assertRaises(AssertionError):
            self._audit_v2_case(ai_ph)

        self.assertEqual(golden.main(["x", "check", SAMPLE_V2, SAMPLE_V2]), 0)
        for t_name, field in (("combat", "combat.mas.el_applied"),
                              ("ai", "ai.first.action"),
                              ("frame", "frame.order.ue_count")):
            alt = copy.deepcopy(cases)
            target = next(c for c in alt if c["type"] == t_name and field in c["expected"])
            target["expected"][field] += 1
            write(self.p("alt_" + t_name), h, alt)
            self.assertEqual(golden.main(["x", "check", SAMPLE_V2, self.p("alt_" + t_name)]), 1)

    def test_v2_scope_sample_and_merge(self):
        c_cb = {"id": "cb1", "kind": "observed", "type": "combat", "source": {"log": "a.log"}, "quirks": [],
                "inputs": {"event": "mas", "difficulty": 0},
                "expected": {"combat.mas.el_applied": 1, "combat.mas.end_seed": "00000001:0000029a"}}
        c_ai = {"id": "ai1", "kind": "observed", "type": "ai", "source": {"log": "b.log"}, "quirks": [],
                "inputs": {"mode": "first", "ai": 6, "state": 0, "difficulty": 0},
                "expected": {"ai.first.action": 0, "ai.first.seed": "00000001:0000029a"}}
        c_fr = {"id": "fr1", "kind": "observed", "type": "frame", "source": {"log": "c.log"}, "quirks": [],
                "inputs": {"scene": "town", "frame_count": 2},
                "expected": {"frame.seeds.missile_init_count": 0, "frame.seeds.kd_drops": []}}
        self.assertEqual(golden.scope_of([c_fr, c_cb, c_ai]), "combat,ai,frame")
        h, v1 = mini()
        self.assertEqual(golden.scope_of(v1 + [drlg_case("m", "maze", 8), c_cb, c_ai, c_fr]),
                         "world,drops,drlg,combat,ai,frame")
        h2 = dict(h, scope="combat,ai,frame")
        write(self.p("v2"), h2, [c_cb, c_ai, c_fr])
        golden.cmd_sample(NS(set=self.p("v2"), out=self.p("s2"), worlds=0, drops=0, drlg=0, combat=1, ai=1, frame=1))
        _, sampled = golden.read_set(self.p("s2"))
        self.assertEqual([x["type"] for x in sampled], ["combat", "ai", "frame"])
        self.assertEqual(golden.main(["x", "coverage", self.p("v2")]), 0)

    def test_synthetic_combat_observed_and_model_check(self):
        import combat
        T = StubCombatTables()
        # 1) MAS0..MAS1
        s0 = (0x00000005, 0x0000029A)
        _, s1 = combat.rng_range(s0, 100)
        mas0 = {"u": {"u": 200, "t": 1, "c": 10, "m": 4, "f": 0, "c4": 0, "s": combat.sd_fmt(s0)},
                "mode": 4, "g": {"frame": 50, "diff": 0, "exp": 1, "pl": 1}}
        mas1 = {"u": 200, "s": combat.sd_fmt(s1)}

        # 2) Melee EV0..EVX (player hits monster with CB, OW, leech, defence block fail)
        sa0 = (0x00000001, 0x0000029A)
        sd0 = (0x00000003, 0x0000029A)
        pa = {"u": 100, "t": 0, "c": 4, "m": 7, "f": 0, "c4": 0, "s": combat.sd_fmt(sa0),
              "st": {"0": 100, "2": 50, "6": 25600, "7": 51200, "8": 12800, "9": 25600, "12": 20, "19": 200,
                     "21": 10, "22": 10, "60": 10, "62": 5, "135": 100, "136": 100}}
        dm = {"u": 200, "t": 1, "c": 10, "m": 1, "f": 0, "c4": 0, "s": combat.sd_fmt(sd0),
              "st": {"2": 20, "6": 25600, "7": 25600, "12": 10, "20": 10, "31": 40, "100": 1}}
        C = combat.Checker(T)
        ar = (50 - 7) * 5 + 200 + T.tohitfactor(4)
        df = C.get_defense(dm)
        ch = combat.tohit_chance(ar, df, 0, 20, 10)["c"]
        r_th, sa1 = combat.rng_range(sa0, 100)
        self.assertLess(r_th, ch)
        r_bl, sd1 = combat.rng_range(sd0, 100)
        self.assertGreaterEqual(r_bl, 10)
        pk0 = [0] * 28
        combat.pset(pk0, combat.F_RES, 1)
        pk_hex0 = struct.pack("<28i", *pk0).hex()
        mn, mx, _, _ = combat.phys_bounds(10 << 8, 10 << 8, 0, 0, 0, 0)
        _, _, lo_b, hi_b = combat.phys_bounds(mn, mx, 0, 100, 0, 0)
        r_ph, sa1p = combat.rng_range(sa1, hi_b - lo_b)
        phys_v = lo_b + r_ph
        _, sa2 = combat.rng_range(sa1p, 1)          # builder burn Range(1)
        pk_bd1 = list(pk0)
        pk_bd1[0] = 0x20
        combat.pset(pk_bd1, combat.F_PHYS, phys_v)
        combat.pset(pk_bd1, combat.F_LIFE, 10)
        combat.pset(pk_bd1, combat.F_MANA, 5)
        combat.pset(pk_bd1, combat.F_BURN, 2)
        pk_bd1_hex = struct.pack("<28i", *pk_bd1).hex()
        pk_rd0_hex = pk_bd1_hex
        pk_rd1 = list(pk_bd1)
        combat.pset(pk_rd1, combat.F_TOTAL, phys_v)
        pk_rd1_hex = struct.pack("<28i", *pk_rd1).hex()
        _, sa3 = combat.rng_range(sa2, 100)         # CB roll (100%)
        _, sa4 = combat.rng_range(sa3, 100)         # OW roll (100%)
        _, sa5 = combat.rng_range(sa4, 2)           # dual life+mana leech overlay Range(2)
        # normal monster, players=1 (hp_pct[1]=100 -> k = 4 + 4 = 8): 25600 - 25600//8 = 22400
        cb_hp = 22400
        # L=20 -> 14*9 + 5*18 + 40 = 126 + 90 + 40 = 256 -> -256
        ow_val = -256
        ll = combat.tdiv(combat.muldiv(phys_v, 10 << 6, 100), 64)
        ml = combat.tdiv(combat.muldiv(phys_v, 5 << 6, 100), 64)
        end_hp = cb_hp - phys_v
        la0 = [25600, 51200, 12800, 25600]
        la1 = [25600 + ll, 51200, 12800 + ml, 25600]

        # 3) Missile MS0..MSX
        sm0 = (0x00000009, 0x0000029A)
        _, sm1 = combat.rng_range(sm0, 100)
        pk_ms = [0] * 28
        combat.pset(pk_ms, combat.F_FIRE, 2560)
        pk_ms_hex = struct.pack("<28i", *pk_ms).hex()
        pk_ms_rd1 = list(pk_ms)
        combat.pset(pk_ms_rd1, combat.F_TOTAL, 2560)
        pk_ms_rd1_hex = struct.pack("<28i", *pk_ms_rd1).hex()

        log_lines = [
            'COMBATLOG {"rev":5}',
            "MAS0 " + json.dumps(mas0),
            "MAS1 " + json.dumps(mas1),
            "EV0 " + json.dumps({"k": "pa", "a": pa, "d": dm, "arPct": 0, "dmgPct": 0,
                                 "ret": min(combat.PLAIN_RETS),
                                 "g": {"frame": 51, "diff": 0, "exp": 1, "pl": 1}}),
            "THB " + json.dumps({"ar": ar, "def": df}),
            "THV " + json.dumps({"ar": ar, "def": df, "pct": 0, "al": 20, "dl": 10}),
            "THR " + json.dumps({"c": ch, "r": r_th, "sa": combat.sd_fmt(sa1)}),
            "DRB " + json.dumps({"u": 200, "b": 10}),
            "DRR " + json.dumps({"u": 200, "lab": "block", "ch": 10, "r": r_bl, "s": combat.sd_fmt(sd1)}),
            "BD0 " + json.dumps({"src": 128, "dmg": 0, "crit": 1, "sa": combat.sd_fmt(sa1), "p": pk_hex0}),
            "RPM " + json.dumps({"v": 0}),
            "RPE " + json.dumps({"w": 10, "phys": 0, "min": mn, "max": mx, "ed": 100,
                                 "s18": 0, "s17": 0, "sa": combat.sd_fmt(sa1)}),
            "BD1 " + json.dumps({"sa": combat.sd_fmt(sa2), "p": pk_bd1_hex}),
            "RD0 " + json.dumps({"p": pk_rd0_hex}),
            "RDP " + json.dumps({"P": 100}),
            "RD1 " + json.dumps({"p": pk_rd1_hex}),
            "AD0 " + json.dumps({"fr": 51, "red": 0, "a": 100, "d": 200, "la": la0, "ld": [25600, 25600],
                                 "sa": combat.sd_fmt(sa2), "sd": combat.sd_fmt(sd1), "p": pk_rd1_hex}),
            "EVH " + json.dumps({"fn": combat.FN_CB, "e": 5, "u": 100, "o": 200, "su": combat.sd_fmt(sa2),
                                 "lu": la0, "lo": [25600, 25600]}),
            "EVR " + json.dumps({"su": combat.sd_fmt(sa3), "so": combat.sd_fmt(sd1),
                                 "lu": la0, "lo": [cb_hp, 25600]}),
            "EVH " + json.dumps({"fn": combat.FN_OW, "e": 5, "u": 100, "o": 200, "su": combat.sd_fmt(sa3),
                                 "lu": la0, "lo": [cb_hp, 25600]}),
            "STA " + json.dumps({"a": 100, "d": 200, "u": 200, "state": 62, "len": 200, "stat": 74, "val": ow_val}),
            "EVR " + json.dumps({"su": combat.sd_fmt(sa4), "so": combat.sd_fmt(sd1),
                                 "lu": la0, "lo": [cb_hp, 25600]}),
            "LE1 " + json.dumps({"sa": combat.sd_fmt(sa5), "la": la1, "st": [10 << 6, 5 << 6, 0]}),
            "AD1 " + json.dumps({"fr": 51, "la": la1, "ld": [end_hp, 25600],
                                 "sa": combat.sd_fmt(sa5), "sd": combat.sd_fmt(sd1)}),
            "EVX " + json.dumps({"fr": 51, "res": 5, "sa": combat.sd_fmt(sa5), "sd": combat.sd_fmt(sd1)}),
            "MS0 " + json.dumps({"k": "pm", "m": 300, "mrec": 7, "sm": combat.sd_fmt(sm0),
                                 "so": combat.sd_fmt(sa5), "sd": combat.sd_fmt(sd1),
                                 "o": dict(pa, s=combat.sd_fmt(sa5)), "d": dict(dm, s=combat.sd_fmt(sd1)),
                                 "p": pk_ms_hex, "g": {"frame": 52, "diff": 0, "exp": 1, "pl": 1}}),
            "AD0 " + json.dumps({"fr": 52, "red": 1, "a": 100, "d": 200, "la": la1, "ld": [25600, 25600],
                                 "sa": combat.sd_fmt(sa5), "sd": combat.sd_fmt(sd1), "p": pk_ms_hex}),
            "RD0 " + json.dumps({"p": pk_ms_hex}),
            "RDP " + json.dumps({"P": 100}),
            "RD1 " + json.dumps({"p": pk_ms_rd1_hex}),
            "LE1 " + json.dumps({"sa": combat.sd_fmt(sa5), "la": la1, "st": [0, 0, 0]}),
            "AD1 " + json.dumps({"fr": 52, "la": la1, "ld": [25600 - 2560, 25600],
                                 "sa": combat.sd_fmt(sa5), "sd": combat.sd_fmt(sd1)}),
            "MSX " + json.dumps({"fr": 52, "sm": combat.sd_fmt(sm1),
                                 "so": combat.sd_fmt(sa5), "sd": combat.sd_fmt(sd1)}),
        ]
        lp = self.p("c37-synth.log")
        with open(lp, "w") as fh:
            fh.write("\n".join(log_lines) + "\n")
        self.assertEqual(golden.detect_event_kind(lp), "combat")
        self.assertEqual(golden.infer_run(lp), "run:2026-10-16-combat")
        cs, n_rep, bad = golden.observed_combat(lp, {"log": "c37-synth.log", "run": "run:2026-10-16-combat"}, T)
        self.assertEqual((len(cs), n_rep, bad), (3, 3, 0))
        ctx = golden.ModelContext(combat_tables=T)
        h = {"golden": "trace", "version": 1, "set": "t", "scope": "combat",
             "game_exe_sha256": None, "tables_digest": None}
        sp = self.p("cb_set.jsonl")
        write(sp, h, cs)
        self.assertEqual(golden.cmd_check(NS(set=sp, candidate=None, model=True, ctx=ctx, fields=None, limit=20)), 0)
        mp = self.p("cb_cand.jsonl")
        self.assertEqual(golden.cmd_model(NS(set=sp, out=mp, ctx=ctx)), 0)
        self.assertEqual(golden.cmd_check(NS(set=sp, candidate=mp, fields=None, limit=20)), 0)
        cs_bad = copy.deepcopy(cs)
        cs_bad[1]["expected"]["combat.deliver.ow_bleed"] = -100
        write(self.p("cb_bad.jsonl"), h, cs_bad)
        self.assertEqual(golden.cmd_check(NS(set=self.p("cb_bad.jsonl"), candidate=None, model=True, ctx=ctx,
                                             fields=None, limit=20)), 1)

    def test_synthetic_ai_observed_and_model_check(self):
        import ai
        AT = StubAiTables()
        ctl13 = bytearray(0x40)
        ctl13[4:8] = (0x005F1440).to_bytes(4, "little")
        s0 = (0x00000001, 0x0000029A)
        s1 = ai.step(s0)
        head1_hex = (b"\x01\x00\x00\x00" * 6 + (0xDEADDEAD).to_bytes(4, "little")).hex()
        aid1 = {
            "u": 0x200000, "id": 1, "c": 1, "ai": 13, "st": 0, "th": 0x005F1440,
            "cx": 0x700000, "g": 0x100000, "mdp": 0x500000, "ctlp": 0x400000, "hp": 0x800000,
            "md": 0, "m": 1, "c4": 0, "x": 100, "y": 100,
            "s0": "%08x:%08x" % s0, "s": "%08x:%08x" % s0, "fr": 80, "diff": 0,
            "ms": 0x600000, "ms2": 734,
            "ctx": [0x400000, 0, 0x300000, 0, 0, 2, 1, 0x600000, 0],
            "ctl": bytes(ctl13).hex(), "head": head1_hex, "aip": AT.aip_hex(1), "sk": AT.sk_hex(1),
            "ad": [15, 0], "t": [0, 0, 1, 1, 101, 100, 0], "pl": [101, 100], "n": 1,
        }
        aib1 = {"k": 1, "n": 1, "fn": 0x005DDF90, "ra": 0x005F14B3, "ecx": 0x100000, "edx": 0x200000,
                "a": [4, 0x300000, 0, 0, 0, 0], "s": "%08x:%08x" % s1, "c": [0, 0, 0], "c4": 0}

        th15 = AT.think_addr(15, 0, 0)
        ctl15 = bytearray(0x40)
        ctl15[4:8] = th15.to_bytes(4, "little")
        ctl15[0x14:0x18] = (3).to_bytes(4, "little")
        ctl15[0x18:0x1C] = (50).to_bytes(4, "little")
        aid2 = dict(aid1, n=2, ai=15, th=th15, fr=100, hp=0, head=None, ctl=bytes(ctl15).hex())
        aib2_1 = {"k": 2, "n": 1, "fn": 0x005DDC30, "ra": th15 + 0x20, "ecx": 0x100000, "edx": 0x200000,
                  "a": [0x770000, 0, 0, 0, 0, 0], "s": "%08x:%08x" % s0, "c": [3, 50, 0], "c4": 0}
        # Include unread caller-stack Saved EBP dwords past word 0 in AIR.bl and unread bl on call 2;
        # observed_ai must strip both so only the read word {"0": [[0, 4]]} enters oracles.
        air2_1 = {"k": 2, "b": 1, "n": 2, "eax": 0x300000, "s": "%08x:%08x" % s0, "c": [3, 50, 0], "c4": 0,
                  "bl": {"0": [4, 0x0026F7CC, 0x0026F878]}}
        aib2_2 = {"k": 2, "n": 3, "fn": 0x005DEAD0, "ra": th15 + 0x40, "ecx": 0x100000, "edx": 0x200000,
                  "a": [14, 64, 0x300000, 0, 0, 0], "s": "%08x:%08x" % s0, "c": [3, 50, 0], "c4": 0}
        air2_2 = {"k": 2, "b": 3, "n": 4, "eax": 1, "s": "%08x:%08x" % s1, "c": [3, 50, 0], "c4": 0,
                  "bl": {"2": [0x0026F894, 0x005F1840]}}
        aix2 = {"k": 2, "s": "%08x:%08x" % s1, "c": [1, 115, 0], "c4": 0}

        lines = [
            "AI logger rev 7 bmax 48",
            "AID " + json.dumps(aid1),
            "AIB " + json.dumps(aib1),
            "AIX " + json.dumps({"k": 1, "s": "%08x:%08x" % s1, "c": [0, 0, 0], "c4": 0}),
            "AID " + json.dumps(aid2),
            "AIB " + json.dumps(aib2_1),
            "AIR " + json.dumps(air2_1),
            "AIB " + json.dumps(aib2_2),
            "AIR " + json.dumps(air2_2),
            "AIX " + json.dumps(aix2),
        ]
        lp = self.p("2026-11-04-ai-r5-synth.log")
        with open(lp, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        self.assertEqual(golden.detect_event_kind(lp), "ai")
        self.assertEqual(golden.infer_run(lp), "run:2026-11-04-ai-r5")
        cs, n_rep, bad = golden.observed_ai(lp, {"log": "2026-11-04-ai-r5-synth.log",
                                                 "run": "run:2026-11-04-ai-r5"}, AT)
        self.assertEqual((len(cs), n_rep, bad), (2, 2, 0))
        self.assertEqual([c["inputs"]["mode"] for c in cs], ["first", "block"])
        self.assertEqual(cs[0]["inputs"]["param_head"][6], [2, 1])
        self.assertEqual(cs[1]["inputs"]["oracles"][0][4], {"0": [[0, 4]]})
        self.assertEqual(cs[1]["inputs"]["oracles"][1][4], {})
        self.assertEqual(cs[1]["expected"]["ai.decision.skills_used"], [[14, 64]])
        for c in cs:
            self._audit_v2_case(c)
        ctx = golden.ModelContext(ai_tables=AT)
        h = {"golden": "trace", "version": 1, "set": "t", "scope": "ai",
             "game_exe_sha256": None, "tables_digest": None}
        sp = self.p("ai_set.jsonl")
        write(sp, h, cs)
        self.assertEqual(golden.cmd_check(NS(set=sp, candidate=None, model=True, ctx=ctx, fields=None, limit=20)), 0)
        cs_bad = copy.deepcopy(cs)
        cs_bad[1]["expected"]["ai.decision.end_ctl"] = [2, 115, 0]
        write(self.p("ai_bad.jsonl"), h, cs_bad)
        self.assertEqual(golden.cmd_check(NS(set=self.p("ai_bad.jsonl"), candidate=None, model=True, ctx=ctx,
                                             fields=None, limit=20)), 1)

    def test_synthetic_frame_observed_and_model_check(self):
        import frame_window as fw
        gs0 = (0x00000011, 0x0000029A)
        gs1 = fw.step(gs0)                  # UnitSeedInit for missile 50
        mis_seed0 = (gs1[0], 0x0000029A)
        gs2 = fw.step(gs1)                  # UnitSeedInit inside KD drop
        gs3 = fw.step(gs2)                  # ItemSeedInit inside KD drop
        ps0 = (0x00000022, 0x0000029A)
        ms0 = (0x00000033, 0x0000029A)
        ms1 = fw.step(ms0)

        lines = [
            'RDY {"logger":"frame","rev":2}',
            "WIN " + json.dumps({"id": 1, "scene": "pack", "len": 2, "start": 1500, "fr": 1500, "rev": 2}),
            "FT0 " + json.dumps({"fr": 1500, "pre": 1499, "gs": fw.fmt(gs0), "hc": 0}),
            "UE0 " + json.dumps({"fr": 1500, "lst": "ef", "ty": 0, "id": 1, "u": 0x11000, "kind": 2,
                                 "site": 0x0053EA40, "gs": fw.fmt(gs0), "us": fw.fmt(ps0)}),
            "XS " + json.dumps({"fr": 1500, "site": fw.UNIT_SEED_SITE, "ra": fw.UNIT_SEED_SITE,
                                "seed": 1, "low": gs0[0]}),
            "QF " + json.dumps({"fr": 1500, "ut": 3, "id": 50, "u": 0x33000, "kind": 1}),
            "UE1 " + json.dumps({"fr": 1500, "id": 1, "site": 0x0053EA40, "gs": fw.fmt(gs1), "us": fw.fmt(ps0)}),
            "UE0 " + json.dumps({"fr": 1500, "lst": "sl", "bk": 28, "ty": 1, "id": 9, "u": 0x22000, "kind": 2,
                                 "site": 0x005B1740, "gs": fw.fmt(gs1), "us": fw.fmt(ms0)}),
            "XS " + json.dumps({"fr": 1500, "site": 0x0045C390, "ra": 0x005F0010, "seed": 2, "low": ms0[0]}),
            "QE " + json.dumps({"fr": 1500, "ut": 1, "id": 9, "u": 0x22000, "kind": 11, "asked": 1501, "bk": 29}),
            "KD " + json.dumps({"fr": 1500, "ty": 1, "id": 8}),
            "XS " + json.dumps({"fr": 1500, "site": fw.UNIT_SEED_SITE, "ra": fw.UNIT_SEED_SITE,
                                "seed": 1, "low": gs1[0]}),
            "XS " + json.dumps({"fr": 1500, "site": fw.ITEM_SEED_SITE, "ra": fw.ITEM_SEED_SITE,
                                "seed": 1, "low": gs2[0]}),
            "UE1 " + json.dumps({"fr": 1500, "id": 9, "site": 0x005B1740, "gs": fw.fmt(gs3), "us": fw.fmt(ms1)}),
            "FT1 " + json.dumps({"fr": 1500, "post": 1500, "gs": fw.fmt(gs3)}),
            "MSG0 " + json.dumps({"fr": 1500, "pl": 0, "len": 5, "id": 1, "op": 3,
                                  "gs": fw.fmt(gs3), "ps": fw.fmt(ps0)}),
            "MSG1 " + json.dumps({"fr": 1500, "gs": fw.fmt(gs3), "ps": fw.fmt(ps0)}),
            "FT0 " + json.dumps({"fr": 1501, "pre": 1500, "gs": fw.fmt(gs3), "hc": 0}),
            "UE0 " + json.dumps({"fr": 1501, "lst": "ef", "ty": 3, "id": 50, "u": 0x33000, "kind": 1,
                                 "site": 0x00541280, "gs": fw.fmt(gs3), "us": fw.fmt(mis_seed0)}),
            "UE1 " + json.dumps({"fr": 1501, "id": 50, "site": 0x00541280,
                                 "gs": fw.fmt(gs3), "us": fw.fmt(mis_seed0)}),
            "UE0 " + json.dumps({"fr": 1501, "lst": "sl", "bk": 29, "ty": 1, "id": 9, "u": 0x22000, "kind": 11,
                                 "site": 0x005A5A90, "gs": fw.fmt(gs3), "us": fw.fmt(ms1)}),
            "UE1 " + json.dumps({"fr": 1501, "id": 9, "site": 0x005A5A90, "gs": fw.fmt(gs3), "us": fw.fmt(ms1)}),
            "FT1 " + json.dumps({"fr": 1501, "post": 1501, "gs": fw.fmt(gs3)}),
            "WEND " + json.dumps({"id": 1, "ok": 1, "frames": 2, "hits": {}, "mono0": 0.0, "mono1": 1.0}),
        ]
        lp = self.p("2026-11-04-frame2-synth.log")
        with open(lp, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        self.assertEqual(golden.detect_event_kind(lp), "frame")
        self.assertEqual(golden.infer_run(lp), "run:2026-11-04-frame2")
        cs, n_rep, bad = golden.observed_frame(lp, {"log": "2026-11-04-frame2-synth.log",
                                                    "run": "run:2026-11-04-frame2"})
        self.assertEqual((len(cs), n_rep, bad), (1, 1, 0))
        e = cs[0]["expected"]
        self.assertEqual(e["frame.seeds.missile_init_count"], 1)
        self.assertEqual(e["frame.seeds.draw_free_runs"], 1)
        self.assertEqual(e["frame.seeds.kd_drops"], [[1, 1]])
        self.assertEqual(e["frame.timers.due"], [1, 1, 0, 1])
        h = {"golden": "trace", "version": 1, "set": "t", "scope": "frame",
             "game_exe_sha256": None, "tables_digest": None}
        sp = self.p("fr_set.jsonl")
        write(sp, h, cs)
        self.assertEqual(golden.main(["x", "check", sp, "--model"]), 0)
        cs_bad = copy.deepcopy(cs)
        cs_bad[0]["expected"]["frame.tick.end_game_seed"] = fw.fmt(gs0)
        write(self.p("fr_bad.jsonl"), h, cs_bad)
        self.assertEqual(golden.main(["x", "check", self.p("fr_bad.jsonl"), "--model"]), 1)
        # Negative control: MSG0 before FT1 inside tick must raise ValueError
        bad_inp = copy.deepcopy(cs[0]["inputs"])
        bad_inp["frames"][0] = [[13, 1, 3], [14], [12]]
        with self.assertRaises(ValueError):
            golden.model_frame(bad_inp)


if __name__ == "__main__":
    unittest.main()
