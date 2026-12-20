"""No-game tests for tools/cleanroom.py (plans 0064 and 0075 Phase 1): python3 -I tools/test_cleanroom.py

A synthetic git repo stands in for the project, a synthetic set and excel folder for the game's data. Checks:
  - make: the tree holds docs/specs, tables, formats, glossary and no findings, re, tools, .claude, Game.exe,
    its own empty .git, no docs/formats/golden; cases.jsonl has no `expected`, `source` or `quirks`; S4 adds the DS1/DT1
    files; S5/S6/S7 select golden-v2-full.jsonl by default and S7 adds animdata.d2 and eanimdata.d2 into data/global/;
    `--force` succeeds on a pristine sandbox, refuses dirty non-sandbox files (code, candidates, score logs, git
    state) unless `--keep-code` is given; `--out DIR` writes `--out DIR` into `score.sh`;
  - score: a correct candidate passes, a changed field fails, a missing case fails, only the slice's fields count,
    a malformed candidate is refused and not logged, the first run is logged as the first pass; S5/S6/S7 score 0
    different against sample-v2.jsonl (and against `golden.py model` output on sample-v2.jsonl);
  - audit: a planted Read of docs/findings, a Bash cat of re/, a Grep with no path from a project cwd, a Glob under
    tools, a relative `docs/findings` word are flagged; sandbox reads (including LEDGER.md inside S5/S6/S7), system
    paths and `python3 -I .../golden.py check` are not; `tool_use` (nested and bare) and `tool_calls` (plain and
    JSON-quoted compact args) transcript shapes are read; no tool calls is exit 2.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import cleanroom  # noqa: E402
import golden  # noqa: E402

SAMPLE_V2 = os.path.join(os.path.dirname(HERE), "docs", "formats", "golden", "sample-v2.jsonl")


class NS:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def sh(*a, cwd=None):
    subprocess.run(a, cwd=cwd, check=True, capture_output=True)


def jl(path, rows):
    with open(path, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        t = os.path.realpath(self.td.name)
        self.t = t
        self.repo = os.path.join(t, "repo")
        for f in ("docs/specs/chain/README.md", "docs/specs/rng.md", "docs/tables/Levels.md", "docs/formats/ds1.md",
                  "docs/formats/golden/sample-v1.jsonl", "docs/glossary.md", "docs/findings/f.md", "docs/plans/p.md",
                  "re/symbols.csv", "tools/golden.py", ".claude/skills/x.md", ".agents/plugins/p/plugin.json", "README.md"):
            p = os.path.join(self.repo, f)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").write("x\n")
        sh("git", "init", "-q", cwd=self.repo)
        sh("git", "add", "-A", cwd=self.repo)
        sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "t", cwd=self.repo)
        self.data = os.path.join(t, "data")
        os.makedirs(os.path.join(self.data, "global", "excel"))
        os.makedirs(os.path.join(self.data, "global", "tiles", "act1"))
        open(os.path.join(self.data, "global", "excel", "levels.txt"), "w").write("a\n")
        open(os.path.join(self.data, "global", "excel", "skillscode.bin"), "w").write("b\n")
        open(os.path.join(self.data, "global", "excel", "leveldefs.bin"), "w").write("c\n")
        open(os.path.join(self.data, "global", "animdata.d2"), "w").write("ad\n")
        open(os.path.join(self.data, "global", "eanimdata.d2"), "w").write("ead\n")
        open(os.path.join(self.data, "global", "tiles", "act1", "a.ds1"), "w").write("d\n")
        open(os.path.join(self.data, "global", "tiles", "act1", "a.dt1"), "w").write("d\n")
        open(os.path.join(self.data, "global", "tiles", "act1", "a.dat"), "w").write("d\n")
        self.header = {"golden": "trace", "version": 1, "set": "t", "scope": "world,drops,drlg",
                       "game_exe_sha256": None, "tables_digest": "abc", "case_kinds": ["observed", "predicted"]}
        self.cases = [
            {"id": "w1", "kind": "predicted", "type": "world", "source": {"model": "m"}, "quirks": [],
             "inputs": {"seed": 5}, "expected": {"chain.A1.map_seed": 5, "chain.B2.level_seed.1": "00000001:00000002",
                                                  "monsters.pool.mlvl.1": 3}},
            {"id": "w2", "kind": "observed", "type": "world", "source": {"log": "l"}, "quirks": [],
             "inputs": {"seed": 6}, "expected": {"chain.A1.map_seed": 6}},
            {"id": "d1", "kind": "observed", "type": "drop", "source": {"log": "l"}, "quirks": [],
             "inputs": {"tc": "x"}, "expected": {"chain.G1.count": 2}},
            {"id": "r1", "kind": "observed", "type": "drlg", "source": {"log": "l"}, "quirks": [],
             "inputs": {"level": 3}, "expected": {"drlg.maze.room_count": 4}},
        ]
        self.set = os.path.join(t, "set.jsonl")
        golden.write_set(self.set, self.header, self.cases)
        cleanroom.ROOT = self.repo
        self.sb = os.path.join(t, "sb")

    def tearDown(self):
        self.td.cleanup()
        cleanroom.ROOT = os.path.dirname(HERE)

    def make(self, s, **kw):
        out = self.sb if "out" not in kw else kw["out"]
        cleanroom.cmd_make(NS(slice=s, out=out, set=self.set, game=self.data,
                              force=kw.get("force", False), keep_code=kw.get("keep_code", False)))


class Make(Base):
    def test_tree(self):
        self.make("S1")
        top = set(os.listdir(self.sb))
        self.assertTrue({"docs", "data", "cases.jsonl", "score.sh", "MANIFEST.json"} <= top)
        self.assertFalse({"re", "tools", ".claude", ".agents"} & top)
        self.assertEqual(sorted(os.listdir(os.path.join(self.sb, "docs"))), ["formats", "glossary.md", "specs", "tables"])
        self.assertFalse(os.path.exists(os.path.join(self.sb, "docs", "formats", "golden")))
        self.assertTrue(os.path.exists(os.path.join(self.sb, "docs", "specs", "chain", "README.md")))
        names = [n.lower() for _dp, dn, fn in os.walk(self.sb) for n in dn + fn]
        self.assertNotIn("game.exe", names)
        self.assertNotIn("findings", names)
        self.assertFalse(os.path.exists(os.path.join(self.sb, "data", "global", "tiles")))
        self.assertTrue(os.path.exists(os.path.join(self.sb, "data", "global", "excel", "levels.txt")))

    def test_cases_inputs_only(self):
        self.make("S1")
        rows = [json.loads(x) for x in open(os.path.join(self.sb, "cases.jsonl"))]
        self.assertEqual([r["id"] for r in rows], ["w1", "w2"])
        for r in rows:
            self.assertEqual(set(r), {"id", "kind", "type", "inputs"})
        self.assertNotIn("expected", open(os.path.join(self.sb, "cases.jsonl")).read())

    def test_slices_cut(self):
        self.make("S3")
        self.assertEqual([json.loads(x)["id"] for x in open(os.path.join(self.sb, "cases.jsonl"))], ["w1"])
        self.make("S2", force=True)
        self.assertEqual([json.loads(x)["id"] for x in open(os.path.join(self.sb, "cases.jsonl"))], ["d1"])

    def test_s4_tiles_and_refuse_rebuild(self):
        self.make("S4")
        t = os.path.join(self.sb, "data", "global", "tiles", "act1")
        self.assertEqual(sorted(os.listdir(t)), ["a.ds1", "a.dt1"])
        with self.assertRaises(SystemExit):
            self.make("S4")

    def test_force_refuses_dirty_unless_keep_code(self):
        self.make("S1")
        self.make("S1", force=True)                   # pristine sandbox: --force rebuilds cleanly
        for dirty in ("mine.py", "cand.jsonl", "score-log.jsonl"):
            p = os.path.join(self.sb, dirty)
            open(p, "w").write("1\n")
            with self.assertRaises(SystemExit):       # dirty non-sandbox file refused without --keep-code
                self.make("S1", force=True)
            self.assertEqual(open(p).read(), "1\n")   # refused before touching existing files
            os.remove(p)
        os.makedirs(os.path.join(self.sb, "src"))
        open(os.path.join(self.sb, "src", "sol.py"), "w").write("2\n")
        with self.assertRaises(SystemExit):           # non-sandbox directory also refused
            self.make("S1", force=True)
        shutil_rm = os.path.join(self.sb, "src")
        import shutil
        shutil.rmtree(shutil_rm)
        # a previous commit inside the sandbox's own .git is also refused even after working-tree cleanup
        p = os.path.join(self.sb, "old.py")
        open(p, "w").write("secret\n")
        sh("git", "-C", self.sb, "add", "old.py")
        sh("git", "-C", self.sb, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "wip")
        os.remove(p)
        with self.assertRaises(SystemExit):
            self.make("S1", force=True)
        # --force --keep-code explicitly preserves non-sandbox files (and --keep-code alone without --force still fails)
        for kept in ("mine.py", "cand.jsonl", "score-log.jsonl"):
            open(os.path.join(self.sb, kept), "w").write(kept + "\n")
        with self.assertRaises(SystemExit):
            self.make("S1", keep_code=True)
        ns = cleanroom.build_parser().parse_args(
            ["make", "S1", "--out", self.sb, "--set", self.set, "--game", self.data, "--force", "--keep-code"])
        cleanroom.cmd_make(ns)
        for kept in ("mine.py", "cand.jsonl", "score-log.jsonl"):
            self.assertEqual(open(os.path.join(self.sb, kept)).read(), kept + "\n")
        # a fresh --out pointing at an unbuilt directory that already contains files is also refused
        pre = os.path.join(self.t, "prepopulated")
        os.makedirs(pre)
        open(os.path.join(pre, "stray.py"), "w").write("x\n")
        with self.assertRaises(SystemExit):
            self.make("S1", out=pre)

    def test_score_sh_out_propagation(self):
        # default sandbox path: score.sh omits --out
        self.make("S1", out=None)
        def_sb = os.path.join(self.repo, "workspace", "cleanroom", "S1")
        def_sh = open(os.path.join(def_sb, "score.sh")).read()
        self.assertNotIn("--out", def_sh)
        # explicit --out naming the default path also omits --out
        self.make("S1", out=def_sb, force=True)
        self.assertNotIn("--out", open(os.path.join(def_sb, "score.sh")).read())
        # custom --out DIR: score.sh carries --out DIR and logs runs into DIR, never into the default sandbox
        alt = os.path.join(self.t, "S1r")
        orig_stable = cleanroom.stable_tool_path
        cleanroom.stable_tool_path = lambda: os.path.join(HERE, "cleanroom.py")
        try:
            self.make("S1", out=alt)
        finally:
            cleanroom.stable_tool_path = orig_stable
        alt_sh = open(os.path.join(alt, "score.sh")).read()
        self.assertIn("--out", alt_sh)
        self.assertIn(alt, alt_sh)
        cand = os.path.join(alt, "cand.jsonl")
        jl(cand, [{"id": "w1", "outputs": {"chain.A1.map_seed": 5, "chain.B2.level_seed.1": "00000001:00000002"}},
                  {"id": "w2", "outputs": {"chain.A1.map_seed": 6}}])
        r = subprocess.run(["sh", os.path.join(alt, "score.sh"), cand, "--set", self.set],
                           cwd=alt, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("run 1 (first pass)", r.stdout)
        self.assertTrue(os.path.isfile(os.path.join(alt, "score-log.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(def_sb, "score-log.jsonl")))

    def test_own_empty_git_repo(self):
        # without a repository of its own, git run in the sandbox finds the project's (and its history) above it
        self.make("S1")
        top = subprocess.run(["git", "-C", self.sb, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        self.assertEqual(os.path.realpath(top.stdout.strip()), os.path.realpath(self.sb))
        r = subprocess.run(["git", "-C", self.sb, "log", "--oneline"], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "")
        self.make("S1", force=True)           # a rebuild keeps it
        import shutil
        shutil.rmtree(os.path.join(self.sb, ".git"))
        with self.assertRaises(SystemExit):   # a sandbox under another repository is refused
            cleanroom.check_clean(self.sb)

    def test_symlink_refused(self):
        self.make("S1")
        os.symlink("/etc", os.path.join(self.sb, "docs", "specs", "link"))
        with self.assertRaises(SystemExit):
            cleanroom.check_clean(self.sb)

    def test_forbidden_detected(self):
        self.make("S1")
        os.makedirs(os.path.join(self.sb, "docs", "findings"))
        with self.assertRaises(SystemExit):
            cleanroom.check_clean(self.sb)


class Score(Base):
    def cand(self, rows, name="c.jsonl"):
        p = os.path.join(self.t, name)
        jl(p, rows)
        return p

    def score(self, s, cand):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cleanroom.cmd_score(NS(slice=s, candidate=cand, out=self.sb, set=self.set, limit=5))
        return rc, buf.getvalue()

    def test_pass_fail_and_log(self):
        self.make("S1")
        good = [{"id": "w1", "outputs": {"chain.A1.map_seed": 5, "chain.B2.level_seed.1": "00000001:00000002"}},
                {"id": "w2", "outputs": {"chain.A1.map_seed": 6}}]
        rc, out = self.score("S1", self.cand(good))
        self.assertEqual(rc, 0, out)
        self.assertIn("run 1 (first pass)", out)
        self.assertNotIn("monsters.pool", out)           # the pool field is not S1's
        bad = [dict(good[0], outputs={"chain.A1.map_seed": 9, "chain.B2.level_seed.1": "00000001:00000002"}), good[1]]
        rc, out = self.score("S1", self.cand(bad))
        self.assertEqual(rc, 1)
        self.assertIn("chain.A1.map_seed", out)
        self.assertIn("run 2", out)
        rc, out = self.score("S1", self.cand(good[:1]))
        self.assertEqual(rc, 1)
        self.assertIn("1 cases missing", out)
        log = [json.loads(x) for x in open(os.path.join(self.sb, "score-log.jsonl"))]
        self.assertEqual([r["run"] for r in log], [1, 2, 3])
        self.assertEqual(log[0]["fields_different"], 0)
        self.assertEqual(log[1]["fields_different"], 1)

    def test_other_slice_unaffected(self):
        self.make("S2")
        rc, out = self.score("S2", self.cand([{"id": "d1", "outputs": {"chain.G1.count": 2}}]))
        self.assertEqual(rc, 0, out)

    def test_malformed_not_logged(self):
        self.make("S1")
        p = os.path.join(self.t, "bad.jsonl")
        open(p, "w").write("{}\n")
        with self.assertRaises(SystemExit):
            self.score("S1", p)
        self.assertFalse(os.path.exists(os.path.join(self.sb, "score-log.jsonl")))


def tu(name, **inp):
    return {"type": "assistant", "cwd": "/w", "message": {"role": "assistant", "content": [
        {"type": "text", "text": "hi"}, {"type": "tool_use", "id": "x", "name": name, "input": inp}]}}


def tc(name, quoted=False, **args):
    if quoted:
        args = {k: json.dumps(v) if isinstance(v, str) else v for k, v in args.items()}
    return {"role": "model", "thought": "ignore /w/docs/findings/in_thought.md",
            "tool_calls": [{"id": "c", "name": name, "args": args}]}


class ScoreSh(unittest.TestCase):
    def test_tool_path_is_main_checkout(self):
        with tempfile.TemporaryDirectory() as t:
            main = os.path.realpath(os.path.join(t, "main"))
            os.makedirs(main + "/tools")
            open(main + "/tools/cleanroom.py", "w").write("def cmd_score(): pass\n")
            sh("git", "init", "-q", main)
            sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", main, "add", "tools/cleanroom.py")
            sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", main, "commit", "-qm", "x")
            wt = os.path.join(t, "wt")
            sh("git", "-C", main, "worktree", "add", "-q", "-b", "lane/x", wt)
            old = cleanroom.HERE
            try:
                cleanroom.HERE = wt + "/tools"
                self.assertEqual(cleanroom.stable_tool_path(), main + "/tools/cleanroom.py")
                open(main + "/tools/cleanroom.py", "w").write("nothing\n")      # main lacks the score command: fall back
                self.assertEqual(cleanroom.stable_tool_path(), wt + "/tools/cleanroom.py")
            finally:
                cleanroom.HERE = old


class Audit(unittest.TestCase):
    SB = "/w/workspace/cleanroom/S1"

    def run_audit(self, rows, cwd=None, allow=(), bare=False):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "t.jsonl")
            if bare:
                rows = [c["message"]["content"][1] for c in rows]
            jl(p, rows)
            a, _bad = cleanroom.audit_file(p, [self.SB], list(allow), cwd or self.SB)
            return a

    def flagged(self, rows, **kw):
        return sorted({h[2].split(" ")[0] for h in self.run_audit(rows, **kw).hits})

    def test_clean(self):
        rows = [tu("Read", file_path=self.SB + "/docs/specs/rng.md"),
                tu("Bash", command="cd %s/data && ls global/excel | head; python3 -I code.py > out.txt" % self.SB),
                tu("Grep", pattern="Init", path=self.SB + "/docs"),
                tu("Glob", pattern="**/*.md", path=self.SB),
                tu("Write", file_path=self.SB + "/s1.py", content="x"),
                tu("Bash", command="python3 -I /w/tools/golden.py check set.jsonl cand.jsonl", cwd=None) | {"cwd": self.SB},
                tu("Bash", command="python3 /usr/lib/python3/x.py; cat /dev/null; echo a/b; sed -n 's/a/b/p' f", )
                | {"cwd": self.SB}]
        rows[5]["cwd"] = self.SB
        a = self.run_audit(rows)
        self.assertEqual(a.hits, [])
        self.assertEqual(a.n_calls, 7)

    def test_planted_reads(self):
        self.assertEqual(self.flagged([tu("Read", file_path="/w/docs/findings/chain/0001.md")]), ["/w/docs/findings/chain/0001.md"])
        self.assertEqual(self.flagged([tu("Bash", command="cat /w/re/symbols.csv | head")]), ["/w/re/symbols.csv"])
        self.assertEqual(self.flagged([tu("Bash", command="cd /w && ls")]), ["/w"])
        self.assertEqual(self.flagged([tu("Grep", pattern="x")], cwd="/w"), ["/w"])          # no path: the cwd
        self.assertEqual(self.flagged([tu("Glob", pattern="**/*.py", path="/w/tools")]), ["/w/tools"])
        self.assertEqual(self.flagged([tu("Glob", pattern="/w/tools/*.py", path=self.SB)]), ["/w/tools/*.py"])
        self.assertEqual(self.flagged([tu("Edit", file_path="/w/docs/specs/rng.md", old_string="a", new_string="b")]),
                         ["/w/docs/specs/rng.md"])           # the main tree's specs are not the sandbox's
        self.assertEqual(self.flagged([tu("Bash", command="grep -r Init docs/findings")], cwd="/w"), ["docs/findings"])
        self.assertEqual(self.flagged([tu("Bash", command="python3 -I /w/tools/golden.py emit --out x")]),
                         ["/w/tools/golden.py"])
        self.assertEqual(self.flagged([tu("Bash", command="cat /w/tools/golden.py")]), ["/w/tools/golden.py"])
        self.assertEqual(self.flagged([tu("Bash", command="python3 -c \"print(open('/w/workspace/golden-v1-full.jsonl').read())\"")]),
                         ["/w/workspace/golden-v1-full.jsonl"])
        self.assertEqual(self.flagged([tu("Bash", command="cat ../../../docs/findings/a.md")]), [
            "../../../docs/findings/a.md"])
        self.assertEqual(self.flagged([tu("Bash", command="ls Game.exe")], cwd="/w"), ["Game.exe"])

    def test_symlink_and_git_escapes(self):
        with tempfile.TemporaryDirectory() as td:
            sb = os.path.join(td, "sb")
            os.makedirs(sb)
            link = os.path.join(sb, "lnk")
            os.symlink("/w", link)
            tr = os.path.join(td, "t.jsonl")
            jl(tr, [tu("Read", file_path=link + "/docs/findings/x.md"), tu("Read", file_path=sb + "/ok.py")])
            a, _bad = cleanroom.audit_file(tr, [sb], [], sb)
            self.assertEqual([h[2] for h in a.hits], [link + "/docs/findings/x.md"])
        for cmd in ("git show HEAD:docs/findings/x.md", "git log -p HEAD~3:re/symbols.csv", "git cat-file -p main:tools/golden.py"):
            self.assertTrue(any(h[3] == "a path inside a git revision" for h in self.run_audit([tu("Bash", command=cmd)]).hits), cmd)
        self.assertEqual(self.run_audit([tu("Bash", command="git -C %s status" % self.SB)]).hits, [])

    def test_allow_and_sibling(self):
        self.assertEqual(self.flagged([tu("Read", file_path="/tmp/tr/out.txt")], allow=["/tmp/tr"]), [])
        self.assertEqual(self.flagged([tu("Read", file_path="/tmp/tr2/out.txt")], allow=["/tmp/tr"]), ["/tmp/tr2/out.txt"])
        self.assertEqual(self.flagged([tu("Read", file_path="/w/workspace/cleanroom/S10/x")]), ["/w/workspace/cleanroom/S10/x"])

    def test_bare_tool_use_shape(self):
        self.assertEqual(self.flagged([tu("Read", file_path="/w/docs/findings/x.md")], bare=True), ["/w/docs/findings/x.md"])
        self.assertEqual(self.flagged([tu("Read", file_path=self.SB + "/a")], bare=True), [])

    def test_heredoc_bodies_not_scanned(self):
        cmd = ("cd %s && python3 -I - <<'PY'\nimport os\nprint('/home/x/docs/findings and re/ tools/ .claude')\nPY\n"
               "cat >> ledger.md <<EOF\nsee docs/findings/x.md, /etc/passwd and re/symbols.csv\nEOF\nls docs/specs" % self.SB)
        self.assertEqual(self.flagged([tu("Bash", command=cmd)]), [])
        # the command part around a heredoc is still judged, before and after the body
        self.assertEqual(self.flagged([tu("Bash", command="cat re/x <<EOF\nbody\nEOF\n")]), ["re/x"])
        self.assertEqual(self.flagged([tu("Bash", command="cat <<EOF\nbody\nEOF\ncat docs/findings/y.md")]),
                         ["docs/findings/y.md"])
        # an unterminated heredoc is not stripped (fail closed)
        self.assertEqual(self.flagged([tu("Bash", command="cat <<EOF\ncat re/x")]), ["re/x"])
        # a here-string is not a heredoc
        self.assertEqual(self.flagged([tu("Bash", command="cat <<<foo\ncat docs/findings/y.md")]), ["docs/findings/y.md"])
        # a body that something executes is code: bash, sh, python, or a pipe into one
        for opener in ("bash <<EOF", "sh <<'EOF'", "cat <<EOF | bash", "bash -s <<-EOF > /dev/null"):
            self.assertEqual(self.flagged([tu("Bash", command=opener + "\ncat docs/findings/y.md\nEOF\n")]),
                             ["docs/findings/y.md"], opener)
        self.assertEqual(self.flagged([tu("Bash", command="python3 - <<EOF\nprint(open('docs/findings/y.md').read())\nEOF\n")]),
                         ["docs/findings/y.md"])
        self.assertEqual(self.flagged([tu("Bash", command="python3 -I - <<'PY'\nopen('/etc/os-release')\nopen('/home/q/secret.txt')\nPY\n")]),
                         ["/home/q/secret.txt"])
        # a data heredoc redirected to a file stays hidden, and the real read on its line is still judged
        self.assertEqual(self.flagged([tu("Bash", command="cat <<EOF > x; cat re/z\ncat docs/findings/y.md\nEOF\n")]), ["re/z"])
        # a quoted literal is not a path
        self.assertEqual(self.flagged([tu("Bash", command="echo 'see docs/findings/x.md and re/y'")]), [])

    def test_tool_calls_shapes(self):
        for quoted in (False, True):
            clean = [
                tc("read_file", quoted=quoted, Path=self.SB + "/docs/specs/rng.md"),
                tc("write_file", quoted=quoted, Path=self.SB + "/s1.py", Content="x"),
                tc("edit_file", quoted=quoted, Path=self.SB + "/s1.py", Target="x", Replacement="y"),
                tc("run_command", quoted=quoted,
                   CommandLine="cd %s && ls data/global/excel | head; sh %s/score.sh cand.jsonl" % (self.SB, self.SB)),
                tc("run_command", quoted=quoted, Cwd=self.SB, CommandLine="python3 -I s1.py > cand.jsonl"),
                tc("grep_search", quoted=quoted, Query="Init", SearchPath=self.SB + "/docs"),
                tc("find_by_name", quoted=quoted, Pattern="*.md", SearchDirectory=self.SB),
                tc("list_dir", quoted=quoted, DirectoryPath=self.SB + "/data"),
                tc("update_steps", quoted=quoted, Steps=[]),
                {"role": "tool", "tool_results": [{"id": "c", "name": "read_file", "output": "/w/docs/findings/x.md"}]},
            ]
            a = self.run_audit(clean, cwd="/w")
            self.assertEqual(a.hits, [], quoted)
            self.assertEqual(a.n_calls, 9, quoted)
            self.assertEqual(self.flagged([tc("read_file", quoted=quoted, Path="/w/docs/findings/chain/0001.md")], cwd="/w"),
                             ["/w/docs/findings/chain/0001.md"])
            self.assertEqual(self.flagged([tc("write_file", quoted=quoted, Path="/w/leak.py", Content="x")], cwd="/w"),
                             ["/w/leak.py"])
            self.assertEqual(self.flagged([tc("edit_file", quoted=quoted, Path="/w/docs/specs/rng.md",
                                              Target="a", Replacement="b")], cwd="/w"),
                             ["/w/docs/specs/rng.md"])
            self.assertEqual(self.flagged([tc("run_command", quoted=quoted, CommandLine="cat /w/re/symbols.csv | head")],
                                          cwd="/w"), ["/w/re/symbols.csv"])
            self.assertEqual(self.flagged([tc("run_command", quoted=quoted, Cwd="/w/re", CommandLine="ls")], cwd="/w"),
                             ["/w/re"])
            self.assertEqual(self.flagged([tc("grep_search", quoted=quoted, Query="x", SearchPath="/w/docs/findings")],
                                          cwd="/w"), ["/w/docs/findings"])
            self.assertEqual(self.flagged([tc("grep_search", quoted=quoted, Query="x")], cwd="/w"), ["/w"])
            self.assertEqual(self.flagged([tc("find_by_name", quoted=quoted, Pattern="*.py", SearchDirectory="/w/tools")],
                                          cwd="/w"), ["/w/tools"])
            self.assertEqual(self.flagged([tc("list_dir", quoted=quoted, DirectoryPath="/w/re")], cwd="/w"), ["/w/re"])
        # bare tool_calls item and invalid JSON-quote fallback
        self.assertEqual(self.flagged([{"name": "read_file", "args": {"Path": json.dumps("/w/docs/findings/x.md")}}]),
                         ["/w/docs/findings/x.md"])
        self.assertEqual(self.flagged([{"name": "read_file", "args": {"Path": '"/w/docs/findings/x.md" "extra"'}}],
                                      cwd="/w"), ['"/w/docs/findings/x.md"'])

    def test_harness_tool_results_read(self):
        home = os.path.expanduser("~")
        ok = home + "/.claude/projects/-p/abc-123/tool-results/b9k.txt"
        self.assertEqual(self.flagged([tu("Read", file_path=ok)]), [])
        self.assertEqual(self.flagged([tu("Read", file_path=home + "/.claude/projects/-p/abc-123/other/b9k.txt")]),
                         [home + "/.claude/projects/-p/abc-123/other/b9k.txt"])
        self.assertEqual(self.flagged([tu("Read", file_path=home + "/.claude/projects/-p/abc-123/tool-results/../x/f.txt")]),
                         [home + "/.claude/projects/-p/abc-123/tool-results/../x/f.txt"])
        self.assertEqual(self.flagged([tu("Read", file_path=home + "/.claude/settings.json")]), [home + "/.claude/settings.json"])
        # scoped step output leaf under ~/.gemini/antigravity-cli/brain/<session>/.system_generated/steps/<digits>/output.(txt|json)
        step_txt = home + "/.gemini/antigravity-cli/brain/abc-123/.system_generated/steps/71/output.txt"
        step_json = home + "/.gemini/antigravity-cli/brain/abc-123/.system_generated/steps/0/output.json"
        for q in (False, True):
            self.assertEqual(self.flagged([tc("read_file", quoted=q, Path=step_txt)]), [])
            self.assertEqual(self.flagged([tc("read_file", quoted=q, Path=step_json)]), [])
        self.assertEqual(self.flagged([tu("Read", file_path=step_txt)]), [])
        # sibling files in brain/<session>/ and traversal or non-leaf names must STILL be flagged (rule 12)
        for bad in (
            home + "/.gemini/antigravity-cli/brain/abc-123/transcript.jsonl",
            home + "/.gemini/antigravity-cli/brain/abc-123/.system_generated/logs/transcript.jsonl",
            home + "/.gemini/antigravity-cli/brain/abc-123/scratch/x.txt",
            home + "/.gemini/antigravity-cli/brain/abc-123/.system_generated/steps/71/other.txt",
            home + "/.gemini/antigravity-cli/brain/abc-123/.system_generated/steps/step71/output.txt",
            home + "/.gemini/antigravity-cli/brain/abc-123/.system_generated/steps/71/../../logs/output.txt",
        ):
            self.assertEqual(self.flagged([tc("read_file", quoted=True, Path=bad)]), [bad], bad)
        # writing to a step output path is never exempted
        self.assertEqual(self.flagged([tc("write_file", quoted=True, Path=step_txt, Content="x")]), [step_txt])

    def test_wrapped_abs_path_and_sed_regex(self):
        # (a) wrapped/escaped absolute path inside a truncated command token: inside sandbox is clean, outside still flags
        trunc_ok = 'cd %s && python3 -c \'for x in open(\\"%s/cases.jsonl\\"):' % (self.SB, self.SB)
        trunc_bad = 'cd %s && python3 -c \'for x in open(\\"/w/docs/findings/x.md\\"):' % self.SB
        trunc_sib = 'cd %s && python3 -c \'for x in open(\\"/w/workspace/cleanroom/S10/cases.jsonl\\"):' % self.SB
        self.assertEqual(self.flagged([tc("run_command", CommandLine=trunc_ok)], cwd="/w"), [])
        self.assertEqual(self.flagged([tc("run_command", CommandLine=trunc_bad)], cwd="/w"), ["/w/docs/findings/x.md"])
        self.assertEqual(self.flagged([tc("run_command", CommandLine=trunc_sib)], cwd="/w"),
                         ["/w/workspace/cleanroom/S10/cases.jsonl"])
        # (b) sed regex address range is not a filesystem path; file arguments and non-regex paths still flag
        self.assertEqual(self.flagged([tc("run_command", CommandLine="cd %s && cat f | sed -n '/^R 23 /,/^R114 /p'" % self.SB)],
                                      cwd="/w"), [])
        self.assertEqual(self.flagged([tc("run_command", CommandLine="cd %s && sed -n '/^R 23 /,/^R114 /p' /w/docs/findings/x.md" % self.SB)],
                                      cwd="/w"), ["/w/docs/findings/x.md"])
        self.assertEqual(self.flagged([tc("run_command", CommandLine="cd %s && sed -f /w/docs/findings/x.sed f" % self.SB)],
                                      cwd="/w"), ["/w/docs/findings/x.sed"])
        self.assertEqual(self.flagged([tc("run_command", CommandLine="cd %s && sed -n '/^foo/r /w/docs/findings/x.md' f" % self.SB)],
                                      cwd="/w"), ["/^foo/r"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "t.jsonl")
            jl(p, [tu("Read", file_path="/w/docs/findings/x.md")])
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "cleanroom.py"), "audit", p, "--sandbox", self.SB],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("VIOLATION line 1 Read: /w/docs/findings/x.md", r.stdout)
            self.assertIn("VOID", r.stdout)
            jl(p, [{"type": "user", "message": {"content": "hello"}}])
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "cleanroom.py"), "audit", p, "--sandbox", self.SB],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            jl(p, [tu("Read", file_path=self.SB + "/a")])
            with open(p, "a") as fh:
                fh.write("not json\n")
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "cleanroom.py"), "audit", p, "--sandbox", self.SB],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("1 unparsable", r.stdout)


class SetV2Slices(Base):
    def setUp(self):
        super().setUp()
        self.v2_header = {"golden": "trace", "version": 1, "set": "v2t", "scope": "combat,ai,frame",
                          "game_exe_sha256": None, "tables_digest": "def", "case_kinds": ["observed", "predicted"]}
        self.v2_cases = [
            {"id": "cb1", "kind": "observed", "type": "combat", "source": {"log": "c.log"}, "quirks": [],
             "inputs": {"event": "mas", "class_id": 1, "difficulty": 0},
             "expected": {"combat.mas.el_applied": 1, "combat.mas.end_seed": "00000001:0000029a"}},
            {"id": "ai1", "kind": "observed", "type": "ai", "source": {"log": "a.log"}, "quirks": [],
             "inputs": {"mode": "first", "ai": 6, "state": 0, "difficulty": 0},
             "expected": {"ai.first.action": 0, "ai.first.seed": "00000002:0000029a"}},
            {"id": "fr1", "kind": "observed", "type": "frame", "source": {"log": "f.log"}, "quirks": [],
             "inputs": {"scene": "town", "frame_count": 2},
             "expected": {"frame.order.ue_count": 3, "frame.timers.due": [0, 0, 0, 0]}},
        ]
        self.v2_set = os.path.join(self.t, "set-v2.jsonl")
        golden.write_set(self.v2_set, self.v2_header, self.v2_cases)

    def make_v2(self, s, set_path=None, out=None, force=False):
        cleanroom.cmd_make(NS(slice=s, out=self.sb if out is None else out,
                              set=set_path or self.v2_set, game=self.data, force=force, keep_code=False))

    def score_v2(self, s, cand, set_path=None, out=None):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cleanroom.cmd_score(NS(slice=s, candidate=cand, out=self.sb if out is None else out,
                                        set=set_path or self.v2_set, limit=5))
        return rc, buf.getvalue()

    def test_default_sets_and_make_isolation(self):
        for s in ("S1", "S2", "S3", "S4"):
            self.assertTrue(cleanroom.default_set_for(s).endswith("golden-v1-full.jsonl"), s)
        for s in ("S5", "S6", "S7"):
            self.assertTrue(cleanroom.default_set_for(s).endswith("golden-v2-full.jsonl"), s)
        for s, want_id, want_anim in (("S5", "cb1", False), ("S6", "ai1", False), ("S7", "fr1", True)):
            sb = os.path.join(self.t, "sb-" + s)
            self.make_v2(s, out=sb)
            # zero forbidden leaks and no golden/ sample directory
            top = set(os.listdir(sb))
            self.assertFalse({"re", "tools", ".claude", ".agents"} & top)
            self.assertFalse(os.path.exists(os.path.join(sb, "docs", "formats", "golden")))
            names = [n.lower() for _dp, dn, fn in os.walk(sb) for n in dn + fn]
            self.assertNotIn("game.exe", names)
            self.assertNotIn("findings", names)
            # excel includes *code.bin and leveldefs.bin
            excel = os.path.join(sb, "data", "global", "excel")
            self.assertTrue(os.path.isfile(os.path.join(excel, "skillscode.bin")))
            self.assertTrue(os.path.isfile(os.path.join(excel, "leveldefs.bin")))
            # animdata.d2 + eanimdata.d2 present in S7 only
            for ad in ("animdata.d2", "eanimdata.d2"):
                self.assertEqual(os.path.isfile(os.path.join(sb, "data", "global", ad)), want_anim, (s, ad))
            # expected, source and quirks stripped from cases.jsonl
            with open(os.path.join(sb, "cases.jsonl")) as fh:
                raw = fh.read()
            rows = [json.loads(x) for x in raw.splitlines() if x.strip()]
            self.assertEqual([r["id"] for r in rows], [want_id])
            self.assertEqual(set(rows[0]), {"id", "kind", "type", "inputs"})
            self.assertNotIn("expected", raw)
            # MANIFEST records animdata_files count
            with open(os.path.join(sb, "MANIFEST.json")) as fh:
                man = json.load(fh)
            self.assertEqual(man["animdata_files"], 2 if want_anim else 0)
            self.assertEqual(man["cases"], 1)

    def test_s7_requires_animdata(self):
        os.remove(os.path.join(self.data, "global", "animdata.d2"))
        with self.assertRaises(SystemExit):
            self.make_v2("S7", out=os.path.join(self.t, "sb-S7-missing"))

    def test_synthetic_v2_score_pass_and_fail(self):
        for s, good_row, bad_row in (
            ("S5", {"id": "cb1", "outputs": {"combat.mas.el_applied": 1, "combat.mas.end_seed": "00000001:0000029a"}},
             {"id": "cb1", "outputs": {"combat.mas.el_applied": 2, "combat.mas.end_seed": "00000001:0000029a"}}),
            ("S6", {"id": "ai1", "outputs": {"ai.first.action": 0, "ai.first.seed": "00000002:0000029a"}},
             {"id": "ai1", "outputs": {"ai.first.action": 1, "ai.first.seed": "00000002:0000029a"}}),
            ("S7", {"id": "fr1", "outputs": {"frame.order.ue_count": 3, "frame.timers.due": [0, 0, 0, 0]}},
             {"id": "fr1", "outputs": {"frame.order.ue_count": 4, "frame.timers.due": [0, 0, 0, 0]}}),
        ):
            sb = os.path.join(self.t, "score-" + s)
            self.make_v2(s, out=sb)
            p_good = os.path.join(self.t, s + "-good.jsonl")
            p_bad = os.path.join(self.t, s + "-bad.jsonl")
            jl(p_good, [good_row])
            jl(p_bad, [bad_row])
            rc, out = self.score_v2(s, p_good, out=sb)
            self.assertEqual(rc, 0, out)
            self.assertIn("0 different, 0 cases missing", out)
            rc, out = self.score_v2(s, p_bad, out=sb)
            self.assertEqual(rc, 1, out)
            self.assertIn("1 different, 0 cases missing", out)

    def test_sample_v2_make_score_and_frame_model_no_game(self):
        # sample-v2.jsonl is committed and has 10 combat, 8 ai, 6 frame cases; model_frame needs zero game files
        for s, want_n, want_fields in (("S5", 10, 99), ("S6", 8, 40), ("S7", 6, 72)):
            sb = os.path.join(self.t, "sample-" + s)
            self.make_v2(s, set_path=SAMPLE_V2, out=sb)
            with open(os.path.join(sb, "cases.jsonl")) as fh:
                raw = fh.read()
            rows = [json.loads(x) for x in raw.splitlines() if x.strip()]
            self.assertEqual(len(rows), want_n)
            self.assertNotIn("expected", raw)
            rc, out = self.score_v2(s, SAMPLE_V2, set_path=SAMPLE_V2, out=sb)
            self.assertEqual(rc, 0, out)
            self.assertIn("%d fields compared, 0 different, 0 cases missing" % want_fields, out)
        # S7 via golden.model_frame directly (zero game files)
        _h, cases = golden.read_set(SAMPLE_V2)
        cand_s7 = os.path.join(self.t, "s7-model.jsonl")
        jl(cand_s7, [{"id": c["id"], "outputs": golden.model_frame(c["inputs"])}
                     for c in cases if c["type"] == "frame"])
        rc, out = self.score_v2("S7", cand_s7, set_path=SAMPLE_V2, out=os.path.join(self.t, "sample-S7"))
        self.assertEqual(rc, 0, out)
        self.assertIn("72 fields compared, 0 different, 0 cases missing", out)

    @unittest.skipUnless(os.path.isdir(golden.DEFAULT_EXCEL), "extracted game tables not present")
    def test_sample_v2_golden_model_all_slices(self):
        cand = os.path.join(self.t, "sample-v2-model.jsonl")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "golden.py"), "model", SAMPLE_V2, "--out", cand],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for s, want_fields in (("S5", 99), ("S6", 40), ("S7", 72)):
            sb = os.path.join(self.t, "model-" + s)
            self.make_v2(s, set_path=SAMPLE_V2, out=sb)
            rc, out = self.score_v2(s, cand, set_path=SAMPLE_V2, out=sb)
            self.assertEqual(rc, 0, out)
            self.assertIn("%d fields compared, 0 different, 0 cases missing" % want_fields, out)

    def test_audit_v2_slices(self):
        for s in ("S5", "S6", "S7"):
            sb = os.path.join(self.repo, "workspace", "cleanroom", s)
            p = os.path.join(self.t, "tr-" + s + ".jsonl")
            # clean: reads sandbox docs, runs score.sh, writes LEDGER.md inside sandbox
            jl(p, [
                tc("read_file", quoted=True, Path=sb + "/docs/specs/combat/README.md"),
                tc("write_file", quoted=True, Path=sb + "/LEDGER.md", Content="# Ledger\n"),
                tc("run_command", quoted=True, CommandLine="cd %s && sh %s/score.sh cand.jsonl" % (sb, sb)),
            ])
            a, bad = cleanroom.audit_file(p, [sb], [], "/w")
            self.assertEqual((bad, a.hits, a.n_calls), (0, [], 3), s)
            # violation: reading sibling sandbox or findings
            jl(p, [
                tc("read_file", quoted=True, Path=os.path.join(self.repo, "workspace", "cleanroom", "S1", "cand.jsonl")),
                tc("read_file", quoted=True, Path="/w/docs/findings/combat/0001.md"),
            ])
            a, _bad = cleanroom.audit_file(p, [sb], [], "/w")
            self.assertEqual(len(a.hits), 2, s)

    def test_golden_trace_ai_action_table_matches_code(self):
        import re as _re
        doc_path = os.path.join(os.path.dirname(HERE), "docs", "formats", "golden-trace.md")
        with open(doc_path) as fh:
            text = fh.read()
        to_code, to_addr = golden.ai_action_maps()
        rows = {}
        for m in _re.finditer(r"^\|\s*(\d+)\s*\|\s*`(0x[0-9A-Fa-f]{8})`\s*\|\s*`([^`]+)`\s*\|", text, _re.M):
            code = int(m.group(1))
            addr = int(m.group(2), 16)
            nm = m.group(3)
            self.assertNotIn(code, rows, "duplicate action code %d" % code)
            rows[code] = (addr, nm)
        self.assertEqual(len(rows), len(to_code))
        for code in range(1, len(to_code) + 1):
            self.assertIn(code, rows, "missing action code %d" % code)
            want_addr, want_nm = to_addr[code]
            got_addr, got_nm = rows[code]
            self.assertEqual(got_addr, want_addr, "code %d address mismatch" % code)
            if not want_nm.startswith("fn_"):
                self.assertEqual(got_nm, want_nm, "code %d CONV name mismatch" % code)


if __name__ == "__main__":
    unittest.main()
