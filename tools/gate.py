"""Docs gate (ADR-0006, plan 0007): mechanical checks on docs/ and re/.

Usage: python3 -I tools/gate.py [--root DIR] [--no-warnings] [--full[=TOOL,...]] [--require-workspace]
       python3 -I tools/gate.py --staged [--also PATH ...] [--root DIR] [--no-warnings]

Implements the fast tier of `docs/method/evidence-rules.md`
§ Mechanical checks, rule for rule:

  errors   E1 fn:/data: anchors vs re/symbols.csv (name, address, kind)
           E2 src:<id> vs the docs/sources.md table
           E3 run:<id> vs `## run:<id>` headings in docs/findings/*/experiments.md and
              docs/formats/experiments.md; an id defined twice is an error
           E4 tbl:/fmt:/struct: vs docs/tables/, docs/formats/, re/types/*.h
           E5 [L] in a spec only under `## Open questions`
           E6 spec front-matter `tags:` counts vs the body
           E7 re/symbols.csv well-formed
           E8 relative markdown links (file and #fragment) resolve, in every tracked .md
              except tools/gate/fixtures/; a link into .agents/, .claude/ or to CLAUDE.md is an error
              even where the file exists (the private harness, ADR-0039)
           E9 every ```mermaid block under docs/ parses (Mermaid's own parser, see below)
           E10 a docs/wiki/ page holds a confidence tag, an fn:/data:/tbl:/struct: anchor or an
               0x00XXXXXX address (ADR-0012)
           E11 a docs/wiki/ page other than README.md has no `based_on:` front matter, or names a
               path that is not a spec, or a spec whose status is not `reviewed`
           E12 a `##` section of a docs/wiki/ page has no relative link into docs/specs/
               (pages with `based_on: [process]` are exempt)
           E13 a docs/backlog/ or docs/backlog/archive/ entry (ADR-0018, ADR-0019): front matter well
               formed (tools/backlog.py), from/to known lanes, status in the enum, a resolution once
               closed, the date equal to the file name's, context links resolving, and no open entry
               in docs/backlog/archive/
           E14 a markdown table row with a different number of cells than its header (every tracked .md)
           E15 a research-map row (docs/specs/README.md) whose status words, first `C n / I n / L n` group
               after a spec link (all three given) or `updated` date differ from the spec it links
           E16 docs/plans/README.md: a row's Status differs from the plan's `Status:`, the link is under
               done/ iff the plan is done or abandoned; docs/plans/README.md and docs/adrs/README.md:
               "Next free number" not above every number in use
           E17 a ```mermaid block under docs/ that parses but does not draw, draws nothing, or loses a
               label on the way to the drawing (see below)
           E18 docs/specs/quirks/README.md disagrees with the specs it indexes: `python3 -I tools/quirks.py
               check` (rules Q1-Q4 there; plan 0057, registered at the plan 0064 Phase 4 review), skipped
               when the index is absent
           E19 an ```illustration block under docs/ (ADR-0034) that does not parse (six keys: id, tool, args,
               seed, illustrates, caption), repeats an id, names no script in tools/, or has an `illustrates`
               link that does not resolve, or a ```widget block (ADR-0037) that does not parse, repeats an id,
               names no folder in tools/widgets/, has a fallback that is neither `text` nor an illustration
               id, or has an `illustrates` link that does not resolve: `python3 -I tools/site_build.py check`
               (registered at the lane/site1 review)
           E20 the publish check's self-tests fail: `python3 -I tools/test_export_check.py` (plan 0070
               Phase 2; fixtures in tools/gate/fixtures/export/). The gate does not run the check on docs/
           E21 a scripted widget under tools/widgets/ (ADR-0037) whose widget.js `compute` differs, under node, from its
               fixture (written by its Python twin), or whose fixture is not what the twin computes now, or whose
               sources fail X13 (node then never runs it; node runs under its permission model, read-only):
               `python3 -I tools/test_widgets.py`; skipped with a warning when node is missing, like E17
           (a rule in DEMOTED is reported as a warning until the files it flags are fixed: plan 0053)
  warnings W1 a [C]/[I] line or table row with no anchor
           W2 a table with a Tag column has a row with an empty tag cell
           W3 a re/symbols.csv row cited by no spec or finding
           W4 a docs/wiki/ page's `based_on:` date is older than the spec's `updated:` date
           W5 the frozen archive docs/backlog.md holds an unstruck entry, or a struck copy of an entry
              that has its own file (in docs/backlog/ or its archive/): run `python3 -I tools/backlog.py
              archive`, which migrates first (a warning, so that a lane merge appending to the archive
              leaves main green until the orchestrator migrates)
           W6 a closed entry (done, moved, dropped) still in docs/backlog/ instead of docs/backlog/archive/:
              run `python3 -I tools/backlog.py archive` (ADR-0019; a warning, because a lane on an older
              branch closes entries in place and the orchestrator sweeps them after the merge)
           W7 a `Total` or `All` table row whose numbers differ from the sum of the rows above (specs, findings, plans)

Wiki front matter (E11, W4): `based_on: [process]`, or a list of `<repo path of a spec> <date>`, either
`based_on: [docs/specs/rng/core.md 2026-10-11, ...]` or one `  - docs/specs/rng/core.md 2026-10-11` line
per spec under `based_on:`. The date is the spec's `updated:` when the page was written.

A finding is a .md under docs/findings/ other than README.md.

E9 runs `node tools/mermaid_check.mjs` once over all blocks (well under a second for ~90 blocks). The
parser is the Mermaid build VS Code ships (MERMAID_SRC below, or $GATE_MERMAID_SRC), copied and
patched to load without a DOM into <checkout>/workspace/cache/mermaid/ (re-copied when the source
changes); nothing is downloaded. A failure is reported at the block's fence line plus the line the
parser names. When node, the bundle, workspace/ or a patch point is missing, E9 is skipped with one
warning and the gate stays usable; $GATE_NO_MERMAID=1 skips it the same way.

E17 runs `node tools/mermaid_render.mjs` over the blocks E9 accepted, as GitHub would draw them: the
Mermaid version GitHub runs (pinned in that script, fetched once by checksum into
<checkout>/workspace/cache/mermaid-render/) in the system's Chromium-family browser ($GATE_BROWSER, else
the first on PATH), loopback only, with HTML entities decoded first as GitHub does. Blocks that drew
clean are remembered there, so only changed blocks are drawn (a cold run over ~430 blocks takes about
20 s). Without node, workspace/, the bundle or a browser it is skipped with one warning, as E9 is.
`python3 -I tools/mermaid_lint.py [PATH...]` runs the same check on its own.

Reads only files under docs/ and re/, plus tracked .md files elsewhere for E8 (and the list of
tracked paths, from `git ls-files` when
--root is a git checkout, else a directory walk). The fast tier never reads workspace/ data; E9 only
keeps its parser cache there. Exit 1 on any error,
0 otherwise; warnings never fail. Stdlib only.

Full tier (--full): also runs every registered parser survey (SURVEYS below) against
<root>/workspace/ and compares the last line of its output, `SURVEY <tool> key=value ...` (integer
counts only), key by key with tools/gate/baselines/<tool>.txt. Any difference, a missing baseline,
a missing input path or a survey without its SURVEY line is an error. --full=TOOL[,TOOL] runs only
those surveys, opt-in ones included; --full=all runs every survey. With workspace/ absent it prints
`SKIPPED: workspace absent` and stays green, unless --require-workspace is given.

Staged mode (--staged): check what a commit would contain instead of the working tree. The git index
of --root is exported to a temporary directory (`git checkout-index -a`), each --also PATH (relative to
--root; the paths a chained `git add` names before the commit runs) is copied over it from the working
tree, or removed from it if absent there (--also may be repeated, its lists add up), and the fast tier runs on that snapshot, listing its files by
a directory walk. Unstaged edits of other files are therefore not seen. Not combinable with --full.
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backlog  # noqa: E402  (tools/backlog.py: the entry format and the archive parser, ADR-0018)

# Pinned Game.exe: image base 0x400000, last section .reloc VA 0x00997000 + 0x23000
# (docs/inventory.md, section table).
IMAGE_LO = 0x00400000
IMAGE_HI = 0x009BA000

FIXTURES = "tools/gate/fixtures/"
# research-map status word for each spec `status:` value (E15)
MAP_STATUS = {"draft": "draft spec"}
# error rules reported at warning level until the files they flag are fixed (plan 0053 Phases 1-2);
# (empty since plan 0063 Phase 2b: the E14 rows were fixed)
DEMOTED = set()
BASELINES = "tools/gate/baselines"

# ---------------------------------------------------------------- full tier: survey registry
#
# One line per survey. argv is relative to the root: argv[0] is the script (run as
# `python3 -I <root>/<script>`), and every argument starting with "workspace/" is a workspace input,
# resolved under the root and glob-expanded (sorted). Each input must exist. The survey's last
# stdout line must be `SURVEY <tool> ...`. opt_in=True keeps a slow survey (over 60 s) out of a
# bare --full; it runs with --full=<tool> or --full=all.
Survey = collections.namedtuple("Survey", "tool argv opt_in", defaults=(False,))

SURVEYS = [
    Survey("ds1", ["tools/ds1.py", "survey", "workspace/merged"]),
    # plan 0016 P0: preset units, paths, groups and LvlPrest records by generator kind (docs/formats/ds1.md)
    Survey("ds1_units", ["tools/ds1.py", "units", "workspace/merged"]),
    # plan 0022 P2: warp slots 0..7, level points 30..33 and waypoint units per LvlPrest record's DS1s
    # (docs/tables/LvlPrest.md § Warp slots)
    Survey("ds1_warps", ["tools/ds1.py", "warps", "workspace/merged", "--quiet"]),
    # plan 0023 P1 follow-up: DS1 objects 269, 397, 455, 573 and pseudo-objects 574..582 per LvlPrest record
    # (docs/tables/Objects.md § DS1 survey)
    Survey("ds1_objects", ["tools/ds1.py", "objects", "workspace/merged", "--quiet"]),
    Survey("dt1", ["tools/dt1.py", "survey", "workspace/merged"]),
    # plan 0017 P0: sub-tile flag bits per orientation, position and LvlType (docs/formats/dt1.md)
    Survey("dt1_subtiles", ["tools/dt1.py", "subtiles", "workspace/merged"]),
    # plan 0017 P0: MonStats2 SizeX/spawnCol/objCol over the pool classes (docs/tables/MonStats2.md)
    Survey("mon_collision", ["tools/mon_survey.py", "collision", "workspace/merged/data/global/excel"]),
    # plan 0025 P0: MonStats stat-column blank patterns, flags, MonProp users (docs/tables/MonStats.md)
    Survey("mon_stats", ["tools/mon_survey.py", "stats", "workspace/merged/data/global/excel", "all", "all"]),
    # samples hashed in docs/formats/d2s.md; d2s-edited/smpsor.d2s is corrupted on purpose, left out
    Survey("d2s", ["tools/d2s.py", "survey", "workspace/merged/data/global/excel",
                   "workspace/samples/d2s/*.d2s",
                   "workspace/samples/d2s-edited/smpbar.d2s", "workspace/samples/d2s-edited/smpsor-fixed.d2s",
                   "workspace/samples/d2s-edited/smpbar-resaved.d2s",
                   "workspace/samples/d2s-edited/smpsor-resaved.d2s"]),
    # the d2s writer (tools/d2s.py build) re-encodes the same saves byte for byte
    Survey("d2s_roundtrip", ["tools/d2s.py", "roundtrip", "workspace/merged/data/global/excel",
                             "workspace/samples/d2s/*.d2s",
                             "workspace/samples/d2s-edited/smpbar.d2s", "workspace/samples/d2s-edited/smpsor-fixed.d2s",
                             "workspace/samples/d2s-edited/smpbar-resaved.d2s",
                             "workspace/samples/d2s-edited/smpsor-resaved.d2s"]),
    Survey("excel", ["tools/excel_survey.py", "workspace/merged", "workspace/logs/merged-manifest.tsv"]),
    # per-column layout diffs behind the table docs' [C] layout tags: every table in tools/excel_layouts.py,
    # cells and unexplained mismatches per table (a broken offset shows as <table>_bad > 0)
    Survey("excel_layout", ["tools/excel_bin.py", "survey", "workspace/merged/data/global/excel"]),
    Survey("dc6", ["tools/dc6.py", "survey", "workspace/merged"]),
    # full bit-level decode of 21 717 files, about 2.5 min on 16 cores (already parallel): opt-in
    Survey("dcc", ["tools/dcc.py", "survey", "workspace/merged"], opt_in=True),
    # leftover_bytes=9: three objects/f9 files with 3 unexplained bytes (docs/formats/cof.md)
    Survey("cof", ["tools/cof.py", "survey", "workspace/merged"]),
    # plan 0068 P3: the 8 COF bundles (docs/formats/cofbundle.md); leftover_bytes=63 is the 3 objects/f9 COFs' 3 extra
    # bytes in 7 bundles
    Survey("cofbundle", ["tools/cofbundle.py", "survey", "workspace/merged"]),
    Survey("tbl", ["tools/tbl.py", "survey", "workspace/merged"]),
    # plan 0077 P1: the 16 local/font/latin/*.tbl files (14 Woo! binary + 2 ASCII), default.map (KAMAP),
    # 14 paired font .dc6 atlases, and 6 .txt files (docs/formats/font-tbl.md)
    Survey("font_tbl", ["tools/font_tbl.py", "survey", "workspace/merged"]),
    # plan 0078 P1: all 18 pal.dat, 16 pal.pl2 sub-table partitions and 72 monster colour .dat files
    # (docs/formats/palette.md)
    Survey("palette", ["tools/palette.py", "survey", "workspace/merged"]),
    # items/palette/*.dat: 21 x 256 split, colors.txt row count, colour-family soft check
    # (family_bad=9: muted grey2/invgrey reds and purples, docs/formats/item-palette.md)
    Survey("itempal", ["tools/palette.py", "itempal", "workspace/merged"]),
    # plan 0078 P1: client skill/missile function IDs and client visual table columns
    # (docs/tables/{Skills,Missiles,Overlay,Composit,compcode,MonStats2}.md)
    Survey("clt_skills", ["tools/clt_skills_survey.py", "workspace/merged/data/global/excel"]),
    # plan 0080 P1: default.key and defaultdebug.key binary format (docs/formats/keymap.md)
    Survey("keymap", ["tools/keymap.py", "survey", "workspace/merged"]),
    # plan 0080 P1: ItemStatCost descfunc/dgrp, SkillDesc descline, AutoMap cels, Inventory 640x480 vs 800x600
    # (docs/tables/{ItemStatCost,SkillDesc,AutoMap,Inventory}.md)
    Survey("ui_tables", ["tools/ui_tables_survey.py", "workspace/merged/data/global/excel"]),
    # plan 0081 P1: five audio MPQs + merged/data/global/sfx, Sounds/MonSounds/SoundEnviron .wav and FK survey
    # (docs/formats/mpq.md, docs/tables/{Sounds,MonSounds,SoundEnviron}.md)
    Survey("audio", ["tools/audio_survey.py", "workspace/merged", "workspace/mpq"]),
    # plan 0022 P0: LvlMaze rows vs maze levels, maze preset ranges, Vis/Warp links, LvlWarp Direction
    # (docs/tables/LvlMaze.md, LvlPrest.md, Levels.md)
    Survey("maze", ["tools/maze_survey.py", "workspace/merged/data/global/excel", "--quiet"]),
    # plan 0026 P0: outdoor levels per generator act, the preset families each act can place (survey rule),
    # the LvlSub records each level rolls, LvlSub DS1 headers (docs/tables/Levels.md, LvlPrest.md, LvlSub.md)
    Survey("outdoor", ["tools/outdoor_survey.py", "workspace/merged", "--quiet"]),
    # plan 0024 P0: property codes, funcs and stats the generation tables use, drop-path counts per func
    # (docs/tables/Properties.md, ItemStatCost.md)
    Survey("prop_survey", ["tools/prop_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0029 P0: gems rows, runeword rows (complete, server, rune counts, property lines, bases)
    # (docs/tables/Gems.md, Runes.md)
    Survey("socket_survey", ["tools/socket_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0030 P0: cubemain rows, every input and output cell decoded (unexplained=0), output kinds
    # (docs/tables/CubeMain.md)
    Survey("cubemain", ["tools/cubemain.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0034 P0: charstats start blocks (items, skills), experience records (class columns, ExpRatio runs),
    # chartemplate rows (docs/tables/CharStats.md, Experience.md, CharTemplate.md)
    Survey("player", ["tools/player_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0032 P0: the MonStats quest-TC classes (TCQuestId, TCQuestCP, TreasureClass4 per difficulty resolved) and
    # the quest items of weapons/armor/misc (docs/tables/MonStats.md § Quest TCs)
    Survey("quest", ["tools/quest_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0042 P0: Levels travel columns (Waypoint per act, QuestFlag/Ex, Portal, Position) and the Objects waypoint
    # and portal rows (docs/tables/Levels.md § Travel, docs/tables/Objects.md § Waypoints and portals)
    Survey("travel", ["tools/travel_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0035 P0: the four *code.bin pools, every byte paired with one formula cell, every string walked as
        # opcodes, variable operands checked against skillcalc/misscalc (docs/formats/calc.md).
    Survey("calc_bytes", ["tools/calc_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0035 P1: every formula cell compiled by tools/calc.py and compared byte for byte with the shipped
    # pools (docs/findings/data/0005)
    Survey("calc", ["tools/calc.py", "compile", "workspace/merged/data/global/excel"]),
    # plan 0031 P0: npc rows and their vendor column groups, per-vendor stockable bases and upgrade cells, gamble
    # rows (docs/tables/Npc.md, Gamble.md, Weapons.md § Vendor columns)
    Survey("vendors", ["tools/vendor_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0033 P0: hireling rows per version, act and difficulty, (Version, Id) groups, name ranges, skill slots
    # (docs/tables/Hireling.md)
    Survey("hireling", ["tools/hireling_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0037 P0: the combat columns (MonStats attack modes and El groups, MonStats2 mode bits, DifficultyLevels,
    # the ItemStatCost combat stats, Weapons/Armor damage, the on-hit States, the Skills damage columns) and the
    # ElemTypes/MonMode/PlrMode code lists (docs/tables/MonStats.md § Combat columns and the docs it links)
    Survey("combat", ["tools/combat_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0041 P0: the aggregation columns of ItemStatCost (op rows and their targets, flags, caps), the States flag
    # bits and the data that names each row, the Skills passive and aura columns, the Sets bonus blocks with SetItems
    # add func, and the Shrines effects (docs/tables/ItemStatCost.md § Aggregation and the docs it links)
    Survey("stats", ["tools/stats_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0043 P0: the price, cost and durability columns (Weapons/Armor/Misc cost, gamble cost, durability and
    # stacks, ItemTypes Repair and throwing flags, ItemStatCost Divide/Multiply/Add, affix and unique/set cost
    # columns, Npc multipliers, Hireling Gold, Skills cost mult/add, Books) (docs/tables/Weapons.md § Economy)
    Survey("economy", ["tools/economy_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0045 P0: the skill and missile dispatch columns (Skills srvstfunc/srvdofunc/srvprgfunc and the columns the
    # start checks name, Missiles server do/hit/damage functions, motion, collision, damage and link columns, PetType),
    # the function family sizes and the tier-A candidate rows (docs/tables/Missiles.md, Skills.md § Dispatch, PetType.md)
    Survey("skills", ["tools/skills_survey.py", "summary", "workspace/merged/data/global/excel"]),
    # plan 0050 P0: animdata.d2 decoded (256 hash blocks, 160-byte records, event bytes) and joined with the COFs of
    # the same name (docs/formats/animdata.md)
    Survey("animdata", ["tools/animdata.py", "survey", "workspace/merged"]),
    # plan 0050 P0: the tables' tokens joined with animdata.d2 (players, monsters, objects), the Skills animation and
    # sequence columns, the rate stats and their users, the monseq sequences (docs/tables/MonSeq.md and the docs it links)
    Survey("anim", ["tools/anim_survey.py", "summary", "workspace/merged"]),
    # plan 0052 P0: the AI index (monai rows, the MonStats records per AI and their reach marks, the g_MonAiTable rows
    # read from the pinned image), the aip/aidel/aidist and skill columns, Aiparms.txt sections, the batch proposal
    # (docs/tables/MonAI.md)
    Survey("ai", ["tools/ai_survey.py", "summary", "workspace/merged/data/global/excel",
                  "workspace/install/app/game.exe"]),
    # plan 0054 P0: the 17 slots of g_PathPlanFuncs and the flags table read from the pinned image, the unit-size
    # columns a path request reads, the Skills rows tied to a path type (docs/tables/PathTypes.md)
    Survey("path", ["tools/path_survey.py", "summary", "workspace/merged/data/global/excel",
                    "workspace/install/app/game.exe"]),
    # plan 0052, lane/r71: AI rows 25 and 94's constants of the code image, rules and checksums (ADR-0031, ai/0019)
    Survey("ai_const", ["tools/ai_const_survey.py", "summary", "workspace/install/app/game.exe"]),
    # plan 0063 P1: the act light clock's three tables of the code image, one rule and the listed rows checked (ADR-0031)
    Survey("actclock", ["tools/actclock_survey.py", "summary", "workspace/install/app/game.exe"]),
    # plan 0076 P1: the LAN TCP/IP static Huffman bit-length and bitmask tables of the code image, rule and doc grid checked (ADR-0031)
    Survey("net_huffman", ["tools/netmsg.py", "huffman-survey", "workspace/install/app/game.exe"]),
    # plan 0055 P0: the kept harness logs of the runs plans 0037-0052 name (classified by frame stamp, unit id and seeds;
    # docs/inventory.md, Kept-log corpus). Reads ~5.6 GB of logs, so opt-in; with workspace/logs absent the tier skips.
    Survey("frame", ["tools/frame_corpus.py", "summary", "workspace/logs"], opt_in=True),
]

# E9: Mermaid parser shipped with VS Code (no download); cache under the checkout's workspace/
MERMAID_SRC = "/usr/share/code/resources/app/extensions/markdown-language-features/markdown-editor-out"
MERMAID_HELPER = "tools/mermaid_check.mjs"
MERMAID_CACHE = "workspace/cache/mermaid"
MERMAID_TIMEOUT = 120
RENDER_HELPER = "mermaid_render.mjs"
RENDER_CACHE = "workspace/cache/mermaid-render"
RENDER_TIMEOUT = 300
RE_MERMAID_OPEN = re.compile(r"^(\s*)(`{3,}|~{3,})\s*mermaid\s*$")

SLOW_SECONDS = 60
SURVEY_TIMEOUT = 1800
RE_SURVEY_LINE = re.compile(r"SURVEY ([a-z0-9_]+)((?: [a-z0-9_]+=-?[0-9]+)+)")

SYMBOLS_HEADER = ["address", "kind", "name", "signature", "confidence", "subsystem", "evidence"]

RE_FNDATA = re.compile(r"\b(fn|data):([A-Za-z_][A-Za-z0-9_]*)@(0x[0-9A-Fa-f]+)")
RE_SRC = re.compile(r"\bsrc:([A-Za-z0-9](?:[A-Za-z0-9_.-]*[A-Za-z0-9])?)")
RE_RUN = re.compile(r"\brun:(\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]*[A-Za-z0-9])")
RE_TBL = re.compile(r"\btbl:([A-Za-z0-9_]+)\.txt\b")
RE_FMT = re.compile(r"\bfmt:([A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?)")
RE_STRUCT = re.compile(r"\bstruct:([A-Za-z_][A-Za-z0-9_]*)")
RE_ANY_ANCHOR = re.compile(r"\b(?:fn|data|struct|tbl|fmt|run|src):[A-Za-z0-9_]|\b0x00[0-9A-Fa-f]{6}\b")
RE_TAG = re.compile(r"\[([CIL])\]")
RE_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
RE_FENCE = re.compile(r"^\s*(```|~~~)")
RE_CODESPAN = re.compile(r"(`+)(.+?)\1")
RE_INLINE_LINK = re.compile(r"\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
RE_REF_DEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
RE_HTML_ANCHOR = re.compile(r"<a\s+(?:[^>]*\s)?(?:id|name)=[\"']([^\"']+)[\"']", re.I)
RE_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
RE_FRONT_TAGS = re.compile(r"^tags:\s*\{([^}]*)\}\s*$", re.M)


class Report:
    def __init__(self):
        self.errors = {}    # rule -> [msg]
        self.warnings = {}
        self.checked = {}   # rule -> count of items checked

    def err(self, rule, path, line, msg):
        if rule in DEMOTED:
            return self.warn(rule, path, line, msg)
        self.errors.setdefault(rule, []).append(f"{path}:{line}: {rule} {msg}")

    def warn(self, rule, path, line, msg):
        self.warnings.setdefault(rule, []).append(f"{path}:{line}: {rule} {msg}")

    def count(self, rule, n=1):
        self.checked[rule] = self.checked.get(rule, 0) + n


# ---------------------------------------------------------------- files

def tracked_files(root):
    """All tracked paths (posix, relative to root). git index if a checkout, else a walk."""
    if os.path.exists(os.path.join(root, ".git")):
        try:
            out = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True,
                                 check=True).stdout
            return {p for p in out.decode("utf-8").split("\0") if p and os.path.isfile(os.path.join(root, p))}
        except (OSError, subprocess.CalledProcessError):
            pass
    found = set()
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        dirnames[:] = [d for d in dirnames
                       if not (rel == "." and d in ("workspace", ".git")) and d != "__pycache__"]
        for f in filenames:
            p = os.path.normpath(os.path.join(rel, f)).replace(os.sep, "/")
            found.add(p)
    return found


def read_text(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as fh:
        return fh.read()


def split_front_matter(text):
    """Return (front_matter or None, body, body_first_line_number)."""
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return "\n".join(lines[1:i]), "\n".join(lines[i + 1:]), i + 2
    return None, text, 1


def is_spec(rel, text):
    if not rel.startswith("docs/specs/"):
        return False
    fm, _, _ = split_front_matter(text)
    return fm is not None and re.search(r"^spec:", fm, re.M) is not None


# ---------------------------------------------------------------- markdown helpers

def iter_lines_outside_fences(text):
    """Yield (lineno, line, in_fence)."""
    in_fence = None
    for n, line in enumerate(text.split("\n"), 1):
        m = RE_FENCE.match(line)
        if m:
            if in_fence is None:
                in_fence = m.group(1)
                yield n, line, True
                continue
            if m.group(1) == in_fence:
                in_fence = None
                yield n, line, True
                continue
        yield n, line, in_fence is not None


def headings(text):
    """[(lineno, level, raw text)] outside code fences."""
    out = []
    for n, line, fenced in iter_lines_outside_fences(text):
        if fenced:
            continue
        m = RE_HEADING.match(line)
        if m:
            out.append((n, len(m.group(1)), m.group(2)))
    return out


def gh_slug(heading_text):
    """GitHub heading anchor: render inline markup, lowercase, keep letters/digits/marks/_/-/space."""
    t = re.sub(r"!?\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\([^)]*\)", r"\1", heading_text)
    parts = re.split(r"(`+)(.+?)\1", t)
    # re.split yields text, ticks, code, text, ticks, code, ...: drop tags only in text parts
    t = "".join(re.sub(r"<[^>]+>", "", p) if k % 3 == 0 else (p if k % 3 == 2 else "")
                for k, p in enumerate(parts))
    t = t.lower()
    kept = []
    for c in t:
        cat = unicodedata.category(c)
        if c in "-_ " or cat[0] in "LNM" or cat == "Pc":
            kept.append(c)
    return "".join(kept).replace(" ", "-")


def heading_slugs(text):
    slugs, seen = set(), {}
    for _, _, h in headings(text):
        s = gh_slug(h)
        if s in seen:
            seen[s] += 1
            slugs.add(f"{s}-{seen[s]}")
        else:
            seen[s] = 0
            slugs.add(s)
    for m in RE_HTML_ANCHOR.finditer(text):
        slugs.add(m.group(1))
    return slugs


def strip_codespans(line):
    return RE_CODESPAN.sub(lambda m: " " * len(m.group(0)), line)


def table_cells(line):
    s = line.strip()
    if not s.startswith("|"):
        return None
    s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    # split on unescaped pipes outside code spans; a span opens with a run of k backticks and
    # closes at the next run of exactly k (CommonMark), an unclosed run is literal text
    cells, cur = [], []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            cur.append(s[i:i + 2])
            i += 2
            continue
        if c == "`":
            j = i
            while j < len(s) and s[j] == "`":
                j += 1
            run = s[i:j]
            k = j
            close = -1
            while k < len(s):
                if s[k] == "`":
                    e = k
                    while e < len(s) and s[e] == "`":
                        e += 1
                    if e - k == len(run):
                        close = e
                        break
                    k = e
                else:
                    k += 1
            if close >= 0:
                cur.append(s[i:close])
                i = close
            else:
                cur.append(run)
                i = j
            continue
        if c == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def is_separator_row(cells):
    return bool(cells) and all(re.fullmatch(r":?-{1,}:?", c) for c in cells if c) and any(cells)


# ---------------------------------------------------------------- registries

def load_symbols(root, rep):
    """E7. Returns {name: (address_int, kind, line)}. Rows E7 rejects are still returned when their
    name and address parse, so a citation of them doesn't add a misleading E1."""
    rel = "re/symbols.csv"
    path = os.path.join(root, rel)
    syms = {}
    if not os.path.isfile(path):
        rep.err("E7", rel, 1, "re/symbols.csv missing")
        return syms
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    if not rows or rows[0] != SYMBOLS_HEADER:
        rep.err("E7", rel, 1, f"header is not {','.join(SYMBOLS_HEADER)}")
        return syms
    by_addr, names_seen = {}, set()
    for i, row in enumerate(rows[1:], 2):
        rep.count("E7")
        if len(row) != len(SYMBOLS_HEADER):
            rep.err("E7", rel, i, f"row has {len(row)} fields, expected {len(SYMBOLS_HEADER)}")
            continue
        r = dict(zip(SYMBOLS_HEADER, row))
        if not re.fullmatch(r"0x00[0-9A-F]{6}", r["address"]):
            rep.err("E7", rel, i, f"address {r['address']!r} does not match 0x00[0-9A-F]{{6}}")
        elif not IMAGE_LO <= int(r["address"], 16) < IMAGE_HI:
            rep.err("E7", rel, i, f"address {r['address']} outside the image "
                                  f"[0x{IMAGE_LO:08X}, 0x{IMAGE_HI:08X})")
        if r["kind"] not in ("func", "data"):
            rep.err("E7", rel, i, f"kind {r['kind']!r} not in {{func, data}}")
        if r["confidence"] not in ("C", "I", "L"):
            rep.err("E7", rel, i, f"confidence {r['confidence']!r} not in {{C, I, L}}")
        ev = r["evidence"].split("#", 1)[0]
        if not ev or not os.path.exists(os.path.join(root, ev)):
            rep.err("E7", rel, i, f"evidence {r['evidence']!r} is not an existing path")
        if not r["name"]:
            rep.err("E7", rel, i, "empty name")
        if r["name"] in names_seen:
            rep.err("E7", rel, i, f"duplicate name {r['name']}")
        names_seen.add(r["name"])
        if r["address"] in by_addr:
            rep.err("E7", rel, i, f"duplicate address {r['address']} (first at line {by_addr[r['address']][1]})")
        else:
            by_addr[r["address"]] = (r["name"], i)
        if r["name"] and r["name"] not in syms and re.fullmatch(r"0x[0-9A-Fa-f]+", r["address"]):
            syms[r["name"]] = (int(r["address"], 16), r["kind"], i)
    return syms


def load_sources(root):
    ids = set()
    path = os.path.join(root, "docs/sources.md")
    if not os.path.isfile(path):
        return ids
    for line in read_text(root, "docs/sources.md").split("\n"):
        cells = table_cells(line)
        if not cells or is_separator_row(cells):
            continue
        m = re.fullmatch(r"`?([^`\s]+)`?", cells[0])
        if m and m.group(1) != "id":
            ids.add(m.group(1))
    return ids


RE_EXPERIMENTS = re.compile(r"docs/findings/[^/]+/experiments\.md|docs/formats/experiments\.md")


def load_runs(root, files, rep):
    """run id -> (file, line) of its `## run:<id>` heading. A second definition is an E3 error."""
    runs = {}
    for rel in files:
        if RE_EXPERIMENTS.fullmatch(rel):
            for n, level, h in headings(read_text(root, rel)):
                m = re.match(r"run:(\S+)", h)
                if level == 2 and m:
                    rid = m.group(1)
                    if rid in runs:
                        rep.err("E3", rel, n, f"run:{rid}: defined twice (first at "
                                              f"{runs[rid][0]}:{runs[rid][1]})")
                    else:
                        runs[rid] = (rel, n)
    return runs


def load_struct_types(root, files):
    names = set()
    for rel in files:
        if re.fullmatch(r"re/types/[^/]+\.h", rel):
            t = read_text(root, rel)
            t = re.sub(r"/\*.*?\*/", " ", t, flags=re.S)
            t = re.sub(r"//[^\n]*", " ", t)
            names.update(re.findall(r"\b(?:struct|union|enum)\s+([A-Za-z_]\w*)", t))
            names.update(re.findall(r"\}\s*([A-Za-z_]\w*)\s*[,;]", t))
            names.update(re.findall(r"\btypedef\s+[^;{}]*?\b([A-Za-z_]\w*)\s*;", t))
    return names


# ---------------------------------------------------------------- checks

def check_anchors(rel, text, kind, ctx, rep):
    """E1-E4 on one doc. kind in {spec, finding, format, table}."""
    lines = text.split("\n")
    for n, line in enumerate(lines, 1):
        if kind in ("spec", "finding"):
            for m in RE_FNDATA.finditer(line):
                rep.count("E1")
                pre, name, addr = m.group(1), m.group(2), int(m.group(3), 16)
                want = "func" if pre == "fn" else "data"
                s = ctx["symbols"].get(name)
                if len(m.group(3)) != 10:
                    rep.err("E1", rel, n, f"{m.group(0)}: address must be 0x + 8 hex digits")
                elif s is None:
                    rep.err("E1", rel, n, f"{m.group(0)}: name {name} not in re/symbols.csv")
                elif s[0] != addr:
                    rep.err("E1", rel, n, f"{m.group(0)}: re/symbols.csv has {name} at 0x{s[0]:08X}")
                elif s[1] != want:
                    rep.err("E1", rel, n, f"{m.group(0)}: {name} is a {s[1]} row, {pre}: needs {want}")
            for m in RE_RUN.finditer(line):
                rep.count("E3")
                if m.group(1) not in ctx["runs"]:
                    rep.err("E3", rel, n, f"run:{m.group(1)}: no `## run:{m.group(1)}` heading in "
                                          f"docs/findings/*/experiments.md or "
                                          f"docs/formats/experiments.md")
            for m in RE_TBL.finditer(line):
                rep.count("E4")
                if m.group(1).lower() not in ctx["tables"]:
                    rep.err("E4", rel, n, f"tbl:{m.group(1)}.txt: no docs/tables/{m.group(1)}.md")
            for m in RE_FMT.finditer(line):
                rep.count("E4")
                if m.group(1) not in ctx["formats"]:
                    rep.err("E4", rel, n, f"fmt:{m.group(1)}: no docs/formats/{m.group(1)}.md")
            for m in RE_STRUCT.finditer(line):
                rep.count("E4")
                if m.group(1) not in ctx["structs"]:
                    rep.err("E4", rel, n, f"struct:{m.group(1)}: type not declared in re/types/*.h")
        for m in RE_SRC.finditer(line):
            rep.count("E2")
            if m.group(1) not in ctx["sources"]:
                rep.err("E2", rel, n, f"src:{m.group(1)}: id not in the docs/sources.md table")


def check_spec_tags(rel, text, rep):
    """E5 and E6."""
    fm, body, first = split_front_matter(text)
    counts = {"C": 0, "I": 0, "L": 0}
    in_oq = False
    for n, line, fenced in iter_lines_outside_fences(body):
        ln = n + first - 1
        if not fenced:
            m = RE_HEADING.match(line)
            if m and len(m.group(1)) <= 2:
                in_oq = len(m.group(1)) == 2 and m.group(2).strip() == "Open questions"
        for t in RE_TAG.findall(line):
            counts[t] += 1
            if t == "L":
                rep.count("E5")
                if not in_oq:
                    rep.err("E5", rel, ln, "[L] outside `## Open questions`")
    rep.count("E6")
    m = RE_FRONT_TAGS.search(fm or "")
    if not m:
        rep.err("E6", rel, 1, "front matter has no `tags: {C: n, I: n, L: n}`")
        return
    declared = {}
    for part in m.group(1).split(","):
        kv = part.split(":")
        if len(kv) == 2 and kv[0].strip() in counts and kv[1].strip().isdigit():
            declared[kv[0].strip()] = int(kv[1].strip())
    fm_line = 1 + (fm or "").split("\n").index(m.group(0)) + 1
    if set(declared) != set(counts):
        rep.err("E6", rel, fm_line, f"tags: must give C, I and L; got {m.group(0)!r}")
        return
    for k in "CIL":
        if declared[k] != counts[k]:
            rep.err("E6", rel, fm_line, f"tags: {k}: {declared[k]} but the body has {counts[k]} [{k}]")


def link_error(rel, t, ctx):
    """None when the relative link t, written in rel, resolves (E8 rules), else the message."""
    path, _, frag = t.partition("#")
    path = unquote(path)
    if path:
        base = os.path.dirname(rel)
        target = os.path.normpath(path.lstrip("/") if path.startswith("/")
                                  else os.path.join(base, path)).replace(os.sep, "/")
        if target.startswith("../") or target == "..":
            return f"link {t}: points outside the repository"
        if target in ("CLAUDE.md", ".claude", ".agents") or target.startswith((".claude/", ".agents/")):
            return (f"link {t}: targets the private agent harness (ADR-0039); link the public file in "
                    "docs/method/ or re/method/, or write a code span")
        if target not in ctx["tracked"]:
            prefix = target.rstrip("/") + "/"
            if (not any(p.startswith(prefix) for p in ctx["tracked"]) or target == ".") and target != ".":
                return f"link {t}: {target} is not a tracked file"
            return None  # a directory with tracked files; no fragment check
    else:
        target = rel
    if frag and target.endswith(".md"):
        slugs = ctx["slug_cache"].get(target)
        if slugs is None:
            slugs = heading_slugs(read_text(ctx["root"], target))
            ctx["slug_cache"][target] = slugs
        if unquote(frag) not in slugs:
            return f"link {t}: no heading with slug #{frag} in {target}"
    return None


def check_links(rel, text, ctx, rep):
    """E8."""
    for n, line, fenced in iter_lines_outside_fences(text):
        if fenced:
            continue
        s = strip_codespans(line)
        targets = [m.group(1) for m in RE_INLINE_LINK.finditer(s)]
        m = RE_REF_DEF.match(s)
        if m:
            targets.append(m.group(1))
        for t in targets:
            t = t.strip()
            if t.startswith("<") and t.endswith(">"):
                t = t[1:-1]
            if not t or RE_SCHEME.match(t) or t.startswith("//"):
                continue
            rep.count("E8")
            msg = link_error(rel, t, ctx)
            if msg:
                rep.err("E8", rel, n, msg)


def logical_units(text):
    """(lineno, text) statements for W1: a table row, or a paragraph / list item with its
    continuation lines (a tag at the start of a wrapped bullet, anchors at its end)."""
    units, cur, start = [], [], 0

    def flush():
        if cur:
            units.append((start, " ".join(cur)))
        cur.clear()

    for n, line, fenced in iter_lines_outside_fences(text):
        st = line.strip()
        if fenced:
            flush()
            if st and not RE_FENCE.match(line):
                units.append((n, line))
            continue
        if not st or RE_HEADING.match(line):
            flush()
            if st:
                units.append((n, line))
            continue
        if st.startswith("|"):
            flush()
            units.append((n, line))
            continue
        if re.match(r"^\s*(?:[-*+]|\d+[.)])\s", line) or not cur:
            flush()
            start = n
        cur.append(line)
    flush()
    return units


def check_warnings_doc(rel, text, rep):
    """W1 and W2 on a spec or finding."""
    _, body, first = split_front_matter(text)
    off = first - 1
    for n, unit in logical_units(body):
        if re.search(r"\[[CI]\]", unit):
            rep.count("W1")
            if not RE_ANY_ANCHOR.search(unit):
                rep.warn("W1", rel, n + off, "[C]/[I] statement without an anchor")
    tag_col = None
    for n, line, fenced in iter_lines_outside_fences(body):
        cells = None if fenced else table_cells(line)
        if cells is None:
            tag_col = None
            continue
        if tag_col is None:
            lowered = [c.strip("`* ").lower() for c in cells]
            tag_col = lowered.index("tag") if "tag" in lowered else -1
            continue
        if tag_col < 0 or is_separator_row(cells):
            continue
        rep.count("W2")
        if tag_col >= len(cells) or not cells[tag_col].strip():
            rep.warn("W2", rel, n + off, "table row with an empty Tag cell")


# ---------------------------------------------------------------- wiki (ADR-0012, plan 0036)

WIKI = "docs/wiki/"
WIKI_INDEX = "docs/wiki/README.md"
RE_WIKI_FORBIDDEN = [
    (re.compile(r"\[[CIL]\]"), "confidence tag"),
    (re.compile(r"\b(?:fn|data|tbl|struct):[A-Za-z_]"), "anchor"),
    (re.compile(r"\b0x00[0-9A-Fa-f]{6}\b"), "address"),
]
RE_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def front_field(fm, name):
    m = re.search(r"^" + re.escape(name) + r":\s*(.*?)\s*$", fm or "", re.M)
    return m.group(1) if m else None


def parse_based_on(fm):
    """`based_on:` -> (entries, index of its line in fm), or (None, None) when absent.
    A flow list `based_on: [a, b]` or a block list of `  - a` lines; each entry is
    `process` or `<repo path of a spec> <YYYY-MM-DD>`."""
    lines = (fm or "").split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"^based_on:\s*(.*?)\s*$", line)
        if not m:
            continue
        rest = m.group(1)
        if rest.startswith("["):
            inner = rest[1:-1] if rest.endswith("]") else rest[1:]
            return [e.strip() for e in inner.split(",") if e.strip()], i
        if rest:
            return [rest], i
        items = []
        for nxt in lines[i + 1:]:
            mm = re.match(r"^\s+-\s+(.*?)\s*$", nxt)
            if not mm:
                break
            items.append(mm.group(1))
        return items, i
    return None, None


def link_targets(line):
    s = strip_codespans(line)
    out = [m.group(1) for m in RE_INLINE_LINK.finditer(s)]
    m = RE_REF_DEF.match(s)
    if m:
        out.append(m.group(1))
    return [t[1:-1] if t.startswith("<") and t.endswith(">") else t for t in out]


def check_wiki(rel, text, ctx, rep):
    """E10-E12 and W4 on a page under docs/wiki/ (ADR-0012)."""
    fm, body, first = split_front_matter(text)
    off = first - 1
    # E10: no tags, anchors or addresses anywhere in the body (code and diagrams included)
    for n, line in enumerate(body.split("\n"), 1):
        for rx, what in RE_WIKI_FORBIDDEN:
            rep.count("E10")
            for m in rx.finditer(line):
                rep.err("E10", rel, n + off, f"{what} {m.group(0)!r} in a wiki page")
    if rel == WIKI_INDEX:
        return
    # E11: a based_on front matter naming reviewed specs (or `process`)
    rep.count("E11")
    entries, idx = parse_based_on(fm)
    fm_line = 2 + (idx or 0)
    if not entries:
        rep.err("E11", rel, 1, "wiki page without a `based_on:` front-matter list")
        return
    if entries == ["process"]:
        return  # a page on how the project works: no spec, no section-link rule
    for e in entries:
        parts = e.split()
        if len(parts) != 2 or not RE_DATE.fullmatch(parts[1]):
            rep.err("E11", rel, fm_line, f"based_on entry {e!r}: expected `docs/specs/<...>.md YYYY-MM-DD` "
                                         f"or the single entry `process`")
            continue
        path, date = parts
        spec = ctx["texts"].get(path)
        if spec is None or not is_spec(path, spec):
            rep.err("E11", rel, fm_line, f"based_on {path}: not a spec (a tracked docs/specs/ page with `spec:`)")
            continue
        sfm, _, _ = split_front_matter(spec)
        status = front_field(sfm, "status")
        if status != "reviewed":
            rep.err("E11", rel, fm_line, f"based_on {path}: status is {status!r}, not 'reviewed'")
            continue
        rep.count("W4")
        updated = front_field(sfm, "updated")
        if updated and RE_DATE.fullmatch(updated) and date < updated:
            rep.warn("W4", rel, fm_line, f"based_on {path} {date}: the spec was updated {updated}")
    # E12: every `##` section links into docs/specs/
    base = os.path.dirname(rel)
    refdefs = {}
    for _, line, fenced in iter_lines_outside_fences(body):
        m = None if fenced else re.match(r"^\s{0,3}\[([^\]]+)\]:\s*(<[^>]*>|\S+)", line)
        if m:
            refdefs[m.group(1).lower()] = m.group(2).strip("<>")

    def into_specs(t):
        path = unquote(t.partition("#")[0])
        if not path or RE_SCHEME.match(path) or path.startswith("//"):
            return False
        return os.path.normpath(os.path.join(base, path)).replace(os.sep, "/").startswith("docs/specs/")

    sections = []   # [lineno, linked] per `##`; None for a `#` heading (ends the section)
    for n, line, fenced in iter_lines_outside_fences(body):
        if fenced:
            continue
        m = RE_HEADING.match(line)
        if m and len(m.group(1)) <= 2:
            sections.append([n + off, False] if len(m.group(1)) == 2 else None)
            continue
        if not sections or sections[-1] is None:
            continue
        ts = link_targets(line)
        ts += [refdefs.get(r.lower(), "") for r in re.findall(r"\]\[([^\]]+)\]", strip_codespans(line))]
        if any(into_specs(t) for t in ts):
            sections[-1][1] = True
    for sec in sections:
        if sec is None:
            continue
        rep.count("E12")
        if not sec[1]:
            rep.err("E12", rel, sec[0], "`##` section with no relative link into docs/specs/")


# ---------------------------------------------------------------- backlog (ADR-0018)

RE_BACKLOG_ENTRY = re.compile(r"docs/backlog/(?:archive/)?[^/]+\.md")


def check_backlog_entry(rel, text, ctx, rep):
    """E13 on one docs/backlog/<entry>.md."""
    rep.count("E13")
    fields, _, errs = backlog.parse_entry(text)
    for n, msg in backlog.check_entry(os.path.basename(rel), fields, errs):
        rep.err("E13", rel, n, msg)
    archived = rel.startswith(backlog.ARCHIVED + "/")
    status = fields.get("status")
    if archived and status == "open":
        rep.err("E13", rel, 1, "open entry in docs/backlog/archive/ (closed entries only): "
                "run `python3 -I tools/backlog.py archive` to move it back")
    if not archived and status in backlog.STATUSES[1:]:
        rep.count("W6")
        rep.warn("W6", rel, 1, f"closed entry (status {status}) outside docs/backlog/archive/: "
                 "run `python3 -I tools/backlog.py archive`")
    elif not archived:
        rep.count("W6")
    lines = text.split("\n")
    for c in fields.get("context") or []:
        n = next((i for i, ln in enumerate(lines, 1) if ln.strip().startswith("-") and c in ln), 1)
        if RE_SCHEME.match(c) or c.startswith("//"):
            continue
        msg = link_error(rel, c, ctx)
        if msg:
            rep.err("E13", rel, n, "context " + msg)


def check_backlog_archive(text, entry_texts, rep):
    """W5 on docs/backlog.md."""
    keys = {}
    for rel, t in entry_texts.items():
        _, body, _ = backlog.parse_entry(t)
        k = backlog.entry_key(backlog.first_paragraph(body))
        if k:
            keys[k] = rel
    _, blocks = backlog.parse_archive(text)
    for b in blocks:
        if b.kind != "entry" or b.pointer():
            continue
        rep.count("W5")
        if not b.struck():
            rep.warn("W5", backlog.ARCHIVE, b.lineno, "unstruck entry in the frozen archive: "
                     "run `python3 -I tools/backlog.py archive`")
            continue
        request, _ = backlog.split_struck(backlog.entry_body(b))
        rel = keys.get(backlog.entry_key(request))
        if rel:
            rep.warn("W5", backlog.ARCHIVE, b.lineno, f"struck copy of {rel} (closed in the archive?): "
                     "run `python3 -I tools/backlog.py archive`")


# ---------------------------------------------------------------- full tier

def parse_survey_line(line, tool):
    """`SURVEY <tool> k=v ...` -> {k: int}, or raise ValueError naming what is wrong."""
    m = RE_SURVEY_LINE.fullmatch(line.strip())
    if not m:
        raise ValueError(f"not a `SURVEY {tool} key=<int> ...` line: {line.strip()[:120]!r}")
    if m.group(1) != tool:
        raise ValueError(f"SURVEY line names tool {m.group(1)!r}, expected {tool!r}")
    out = {}
    for kv in m.group(2).split():
        k, v = kv.split("=")
        if k in out:
            raise ValueError(f"key {k} repeated")
        out[k] = int(v)
    return out


def select_surveys(spec, registry):
    """--full value -> the surveys to run. 'default': all but opt-in; 'all'; or a comma list."""
    if spec == "default":
        return [sv for sv in registry if not sv.opt_in]
    if spec == "all":
        return list(registry)
    names = [n for n in spec.split(",") if n]
    known = {sv.tool: sv for sv in registry}
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError(f"unknown survey(s) {', '.join(unknown)}; registered: {', '.join(known)}")
    return [known[n] for n in names]


def resolve_argv(root, sv):
    """Survey argv -> (command, missing inputs)."""
    cmd, missing = [sys.executable, "-I", os.path.join(root, sv.argv[0])], []
    for a in sv.argv[1:]:
        if not a.startswith("workspace/"):
            cmd.append(a)
            continue
        path = os.path.join(root, a)
        if glob.has_magic(a):
            hits = sorted(glob.glob(path))
            if not hits:
                missing.append(a)
            cmd.extend(hits)
        elif os.path.exists(path):
            cmd.append(path)
        else:
            missing.append(a)
    return cmd, missing


def run_survey(root, sv):
    """Run one survey and diff its SURVEY line with the baseline. -> (errors, seconds, line)."""
    errs = []
    base_rel = f"{BASELINES}/{sv.tool}.txt"
    base_path = os.path.join(root, base_rel)
    baseline = None
    if not os.path.isfile(base_path):
        errs.append(f"{base_rel}: no baseline")
    else:
        lines = [ln for ln in read_text(root, base_rel).splitlines() if ln.strip()]
        try:
            if len(lines) != 1:
                raise ValueError(f"{len(lines)} non-empty lines, expected 1")
            baseline = parse_survey_line(lines[0], sv.tool)
        except ValueError as e:
            errs.append(f"{base_rel}: {e}")
    cmd, missing = resolve_argv(root, sv)
    if missing:
        errs.append(f"{sv.tool}: input missing under the root: {', '.join(missing)}")
        return errs, 0.0, None
    t0 = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, timeout=SURVEY_TIMEOUT)
    except subprocess.TimeoutExpired:
        errs.append(f"{sv.tool}: timed out after {SURVEY_TIMEOUT} s")
        return errs, time.monotonic() - t0, None
    dt = time.monotonic() - t0
    out = proc.stdout.decode("utf-8", "replace").splitlines()
    last = out[-1] if out else ""
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        errs.append(f"{sv.tool}: survey exit {proc.returncode}" + (f" ({tail[-1][:160]})" if tail else ""))
    try:
        now = parse_survey_line(last, sv.tool)
    except ValueError as e:
        errs.append(f"{sv.tool}: last output line: {e}")
        return errs, dt, None
    if baseline is not None:
        for k in list(baseline) + [k for k in now if k not in baseline]:
            if k not in now:
                errs.append(f"{sv.tool}: {k}: baseline {baseline[k]}, survey has no such key")
            elif k not in baseline:
                errs.append(f"{sv.tool}: {k}: not in baseline, survey {now[k]}")
            elif baseline[k] != now[k]:
                errs.append(f"{sv.tool}: {k}: baseline {baseline[k]}, survey {now[k]} ({now[k] - baseline[k]:+d})")
    return errs, dt, last.strip()


def run_full(root, spec="default", require_workspace=False, registry=None, out=None):
    """Full tier. Prints its own lines; returns the number of errors."""
    out = out or sys.stdout
    registry = SURVEYS if registry is None else registry
    print("\nFull tier (survey baselines):", file=out)
    try:
        chosen = select_surveys(spec, registry)
    except ValueError as e:
        print(f"  ERROR {e}", file=out)
        print("gate full tier: RED, 1 errors", file=out)
        return 1
    if not os.path.isdir(os.path.join(root, "workspace")):
        print("SKIPPED: workspace absent", file=out)
        if require_workspace:
            print("gate full tier: RED, workspace absent and --require-workspace given", file=out)
            return 1
        print("gate full tier: SKIPPED", file=out)
        return 0
    nerr, total = 0, 0.0
    skipped = [sv.tool for sv in registry if sv not in chosen and sv.opt_in]
    for sv in chosen:
        errs, dt, line = run_survey(root, sv)
        total += dt
        nerr += len(errs)
        slow = f" (over {SLOW_SECONDS} s: mark it opt_in in SURVEYS)" if dt > SLOW_SECONDS and not sv.opt_in else ""
        print(f"S {sv.tool:6} {'FAIL' if errs else 'ok':4} {dt:7.2f} s{slow}", file=out)
        for e in errs:
            print(f"  {e}", file=out)
        if errs and line:
            print(f"  now: {line}", file=out)
    if skipped:
        print(f"opt-in, not run: {', '.join(skipped)} (use --full=<tool> or --full=all)", file=out)
    print(f"gate full tier: {'RED' if nerr else 'GREEN'}, {len(chosen)} surveys, {nerr} errors, "
          f"{total:.2f} s", file=out)
    return nerr


# ---------------------------------------------------------------- E9 mermaid blocks

def mermaid_blocks(text):
    """Yield (fence_lineno, body) for each ```mermaid block; the fence's indent is stripped."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        m = RE_MERMAID_OPEN.match(lines[i])
        fm = m or re.match(r"^(\s*)(`{3,}|~{3,})", lines[i])
        if not fm:
            i += 1
            continue
        indent, fence = fm.group(1), fm.group(2)
        close = re.compile(r"^\s*" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$")
        j = i + 1
        while j < len(lines) and not close.match(lines[j]):
            j += 1
        if m:
            body = [ln[len(indent):] if ln.startswith(indent) else ln.lstrip() for ln in lines[i + 1:j]]
            yield i + 1, "\n".join(body)
        i = j + 1


def check_mermaid(blocks, cache_root, rep):
    """blocks: [(rel, fence_lineno, body)]. One helper run; skip with one E9 warning if unavailable.
    Returns the blocks not refused, for E17."""
    if not blocks:
        return []

    def skip(why):
        rep.warn("E9", MERMAID_HELPER, 0, f"skipped, {len(blocks)} mermaid blocks not parsed: {why}")
        return blocks
    if os.environ.get("GATE_NO_MERMAID"):
        return skip("GATE_NO_MERMAID is set")
    node = shutil.which("node")
    if not node:
        return skip("node not on PATH")
    src = os.environ.get("GATE_MERMAID_SRC", MERMAID_SRC)
    if not os.path.isdir(src):
        return skip(f"Mermaid bundle not found at {src}")
    helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mermaid_check.mjs")
    if not os.path.isdir(os.path.join(cache_root, "workspace")):
        return skip("no workspace/ for the parser cache")
    payload = json.dumps({"blocks": [{"id": k, "text": b[2]} for k, b in enumerate(blocks)]})
    try:
        proc = subprocess.run([node, helper, "--src", src, "--cache", os.path.join(cache_root, MERMAID_CACHE)],
                              input=payload, capture_output=True, text=True, timeout=MERMAID_TIMEOUT)
        res = json.loads(proc.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as e:
        return skip(f"helper failed ({type(e).__name__})")
    if "skip" in res:
        return skip(res["skip"])
    rep.count("E9", len(res.get("results", [])))
    refused = set()
    for r in res.get("results", []):
        if r["ok"]:
            continue
        refused.add(r["id"])
        rel, fence, _ = blocks[r["id"]]
        line = fence + r["line"] if r.get("line") else fence
        rep.err("E9", rel, line, f"mermaid parse error: {r['message']}")
    return [b for k, b in enumerate(blocks) if k not in refused]


# ---------------------------------------------------------------- E17 mermaid blocks drawn

def render_mermaid(blocks, cache_root, redraw=False):
    """blocks: [(rel, fence_lineno, body)]. Returns (skip_reason, [(rel, fence_lineno, message)])."""
    if os.environ.get("GATE_NO_MERMAID"):
        return "GATE_NO_MERMAID is set", []
    node = shutil.which("node")
    if not node:
        return "node not on PATH", []
    if not os.path.isdir(os.path.join(cache_root, "workspace")):
        return "no workspace/ for the bundle and the cache", []
    helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), RENDER_HELPER)
    cmd = [node, helper, "--dir", os.path.join(cache_root, RENDER_CACHE)] + (["--redraw", "1"] if redraw else [])
    payload = json.dumps({"blocks": [{"id": k, "text": b[2]} for k, b in enumerate(blocks)]})
    try:
        proc = subprocess.run(cmd, input=payload, capture_output=True, text=True, timeout=RENDER_TIMEOUT)
        res = json.loads(proc.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as e:
        return f"helper failed ({type(e).__name__})", []
    if "skip" in res:
        return res["skip"], []
    return None, [(blocks[r["id"]][0], blocks[r["id"]][1], r["message"]) for r in res["results"] if not r["ok"]]


def check_mermaid_render(blocks, cache_root, rep):
    if not blocks:
        return
    why, failures = render_mermaid(blocks, cache_root)
    if why:
        rep.warn("E17", "tools/" + RENDER_HELPER, 0, f"skipped, {len(blocks)} mermaid blocks not drawn: {why}")
        return
    rep.count("E17", len(blocks))
    for rel, fence, message in failures:
        rep.err("E17", rel, fence, f"mermaid drawing: {message}")


# ---------------------------------------------------------------- E14, E15, E16, W7 (plan 0053)

def iter_tables(text):
    """Yield (header_lineno, [(lineno, cells)]) for each markdown table outside code fences.

    A table is a run of lines starting with `|` whose second line is a separator row."""
    run = []

    def flush():
        if len(run) >= 2 and is_separator_row(run[1][1]):
            return (run[0][0], list(run))
        return None

    for n, line, fenced in iter_lines_outside_fences(text):
        cells = None if fenced else table_cells(line)
        if cells is not None:
            run.append((n, cells))
            continue
        t = flush()
        run.clear()
        if t:
            yield t
    t = flush()
    if t:
        yield t


def check_table_cells(rel, text, rep):
    """E14: every row of a table has as many cells as its header."""
    for _, rows in iter_tables(text):
        rep.count("E14")
        width = len(rows[0][1])
        for n, cells in rows[1:]:
            if len(cells) != width:
                rep.err("E14", rel, n, f"table row has {len(cells)} cells, its header has {width}")


RE_TAGS_GROUP = re.compile(r"\bC (\d+) / I (\d+)(?: / L (\d+))?")
RE_MAP_UPDATED = re.compile(r"\bupdated (\d{4}-\d{2}-\d{2})")
RE_SPEC_PATH = re.compile(r"docs/specs/.+\.md")


def spec_front(text, name):
    fm, _, _ = split_front_matter(text)
    return front_field(fm, name) if fm is not None else None


def check_map_rows(rel, text, ctx, rep):
    """E15: a research-map row's status words, tag counts and update date vs the spec it links."""
    for n, line, fenced in iter_lines_outside_fences(text):
        if fenced:
            continue
        cells = table_cells(line)
        if not cells or is_separator_row(cells) or len(cells) < 2:
            continue
        cell = cells[-1]
        links = list(RE_INLINE_LINK.finditer(cell))
        specs = []
        for i, m in enumerate(links):
            target = m.group(1).strip("<>").split("#")[0]
            path = os.path.normpath(os.path.join(os.path.dirname(rel), unquote(target))).replace(os.sep, "/")
            if RE_SPEC_PATH.fullmatch(path) and path in ctx["texts"] and is_spec(path, ctx["texts"][path]):
                end = links[i + 1].start() if i + 1 < len(links) else len(cell)
                specs.append((path, cell[m.end():end]))
        if not specs:
            continue
        rep.count("E15")
        words = cell.split(" \u00b7 ", 1)[0].replace("**", "").strip() if " \u00b7 " in cell else ""
        first = specs[0][0]
        status = spec_front(ctx["texts"][first], "status")
        want = MAP_STATUS.get(status, status)
        if words != want:
            rep.err("E15", rel, n, f"status words {(words or cell)[:40]!r} differ from {first} status: "
                    f"{status} (the map says {want!r})")
        for path, seg in specs:
            fmtext = ctx["texts"][path]
            m = RE_TAGS_GROUP.search(seg)
            fm, _, _ = split_front_matter(fmtext)
            mt = RE_FRONT_TAGS.search(fm or "")
            if m and m.group(3) is None:
                rep.err("E15", rel, n, f"tags {m.group(0)!r} after {path} give no L: write C n / I n / L n")
            elif m and mt:
                have = {k: int(v) for k, v in re.findall(r"([CIL]):\s*(\d+)", mt.group(1))}
                got = {"C": int(m.group(1)), "I": int(m.group(2))}
                got["L"] = int(m.group(3))
                if any(have.get(k) != v for k, v in got.items()):
                    rep.err("E15", rel, n, f"tags {m.group(0)!r} after {path} differ from its tags: "
                            f"C {have.get('C')} / I {have.get('I')} / L {have.get('L')}")
            mu = RE_MAP_UPDATED.search(seg)
            upd = spec_front(fmtext, "updated")
            if mu and upd and mu.group(1) != upd.strip():
                rep.err("E15", rel, n, f"updated {mu.group(1)} after {path} differs from its updated: {upd.strip()}")


RE_PLAN_FILE = re.compile(r"docs/plans/(?:done/)?(\d{4})-[^/]+\.md")
RE_PLAN_STATUS = re.compile(r"^>\s*\*\*Status:\*\*\s*(.*)$", re.M)
RE_NEXT_FREE = re.compile(r"Next free number:\s*\*\*(\d+)\*\*")


def check_index_numbers(rel, text, files, dirname, rep):
    """E16: the 'Next free number' of an index exceeds every number in use."""
    used = []
    for p in files:
        m = re.fullmatch(r"docs/" + dirname + r"/(?:done/)?(\d{4})-[^/]+\.md", p)
        if m:
            used.append(int(m.group(1)))
    m = RE_NEXT_FREE.search(text)
    rep.count("E16")
    if not m:
        rep.err("E16", rel, 1, "no 'Next free number: **NNNN**' line")
    elif used and int(m.group(1)) <= max(used):
        n = text[:m.start()].count("\n") + 1
        rep.err("E16", rel, n, f"next free number {m.group(1)} is not above the highest in use, {max(used):04d}")


def check_plans_index(rel, text, ctx, rep):
    """E16 on docs/plans/README.md: row Status vs the plan's Status:, done/ placement, next free number."""
    check_index_numbers(rel, text, ctx["tracked"], "plans", rep)
    for n, line, fenced in iter_lines_outside_fences(text):
        if fenced:
            continue
        cells = table_cells(line)
        if not cells or len(cells) < 3 or is_separator_row(cells):
            continue
        m = RE_INLINE_LINK.search(cells[0])
        if not m:
            continue
        target = m.group(1).strip("<>").split("#")[0]
        path = os.path.normpath(os.path.join(os.path.dirname(rel), unquote(target))).replace(os.sep, "/")
        if not RE_PLAN_FILE.fullmatch(path) or path not in ctx["texts"]:
            continue
        rep.count("E16")
        ms = RE_PLAN_STATUS.search(ctx["texts"][path])
        if not ms:
            rep.err("E16", rel, n, f"{path} has no `Status:` line")
            continue
        value = re.sub(r"[^a-z]+", " ", ms.group(1).lower()).split()
        value = value[0] if value else ""
        cell = re.sub(r"[^a-z]+", " ", cells[2].lower()).split()
        if not cell or cell[0] != value:
            rep.err("E16", rel, n, f"status cell {cells[2][:30]!r} does not start with {path}'s Status: {value!r}")
        if ("/done/" in "/" + path) != (value in ("done", "abandoned")):
            rep.err("E16", rel, n, f"{path} with Status: {value} is {'' if '/done/' in path else 'not '}under done/")


NUM_SEPARATORS = " \u00a0\u202f\u2009,"


def table_number(cell):
    s = cell.replace("**", "").strip()
    for c in NUM_SEPARATORS:
        s = s.replace(c, "")
    return int(s) if re.fullmatch(r"-?\d+", s) else None


def check_totals(rel, text, rep):
    """W7: a `Total` row's numeric cells equal the sum of the numeric cells above them."""
    for _, rows in iter_tables(text):
        start = 2
        for i, (n, cells) in enumerate(rows):
            if i < 2 or cells[0].replace("**", "").strip().lower() not in ("total", "all"):
                continue
            rep.count("W7")
            for col in range(1, len(cells)):
                want = table_number(cells[col])
                if want is None:
                    continue
                vals = [table_number(r[1][col]) for r in rows[start:i] if col < len(r[1])]
                got = sum(v for v in vals if v is not None)
                if got != want:
                    rep.warn("W7", rel, n, f"Total, column {col + 1}: {want}, the rows above sum to {got}")
            start = i + 1


# ---------------------------------------------------------------- driver

RULES = [
    ("E1", "fn:/data: anchors resolve in re/symbols.csv"),
    ("E2", "src: anchors in docs/sources.md"),
    ("E3", "run: anchors have an experiments.md heading"),
    ("E4", "tbl:/fmt:/struct: anchors have a doc or type"),
    ("E5", "[L] only under Open questions (specs)"),
    ("E6", "front-matter tag counts (specs)"),
    ("E7", "re/symbols.csv rows well-formed"),
    ("E8", "relative links and #fragments resolve"),
    ("E9", "mermaid blocks parse"),
    ("E17", "mermaid blocks draw, labels intact"),
    ("E18", "quirks index matches the specs (tools/quirks.py check)"),
    ("E19", "illustration blocks parse and resolve (tools/site_build.py check)"),
    ("E20", "the export publish check's and builder's self-tests pass (tools/test_export_check.py, test_export_build.py, test_export_widgets.py)"),
    ("E21", "each widget's compute matches its Python twin's fixture under node (tools/test_widgets.py)"),
    ("E10", "no tags, anchors or addresses in the wiki"),
    ("E11", "wiki pages based_on reviewed specs"),
    ("E12", "wiki sections link a spec"),
    ("E13", "backlog entries well formed"),
    ("E14", "table rows have as many cells as the header"),
    ("E15", "research-map rows match the specs they link"),
    ("E16", "plans index matches the plans; next free numbers"),
    ("W1", "[C]/[I] statements carry an anchor"),
    ("W2", "Tag cells filled"),
    ("W3", "symbols cited by a spec or finding"),
    ("W4", "wiki based_on dates current"),
    ("W5", "no live entry in the frozen backlog archive"),
    ("W6", "closed backlog entries in docs/backlog/archive/"),
    ("W7", "Total and All rows equal the sum above"),
]


def run_gate(root, cache_root=None):
    """cache_root: the checkout whose workspace/ holds the E9 parser cache (default root)."""
    rep = Report()
    tracked = tracked_files(root)
    scoped = sorted(p for p in tracked if p.startswith(("docs/", "re/")))
    mds = [p for p in scoped if p.endswith(".md")]
    # E8 covers every tracked .md except the gate's own test fixtures
    link_mds = sorted(p for p in tracked if p.endswith(".md") and not p.startswith(FIXTURES))
    texts = {p: read_text(root, p) for p in set(mds) | set(link_mds)}
    ctx = {
        "root": root,
        "tracked": tracked,
        "symbols": load_symbols(root, rep),
        "sources": load_sources(root),
        "runs": load_runs(root, scoped, rep),
        "tables": {os.path.basename(p)[:-3].lower() for p in scoped
                   if re.fullmatch(r"docs/tables/[^/]+\.md", p)},
        "formats": {os.path.basename(p)[:-3] for p in scoped
                    if re.fullmatch(r"docs/formats/[^/]+\.md", p)},
        "structs": load_struct_types(root, scoped),
        "slug_cache": {},
        "texts": texts,
    }
    cited = []
    for rel in mds:
        text = texts[rel]
        if is_spec(rel, text):
            kind = "spec"
        elif rel.startswith("docs/findings/") and os.path.basename(rel) != "README.md":
            kind = "finding"
        elif rel.startswith("docs/formats/"):
            kind = "format"
        elif rel.startswith("docs/tables/"):
            kind = "table"
        else:
            kind = None
        if kind:
            check_anchors(rel, text, kind, ctx, rep)
        if kind == "spec":
            check_spec_tags(rel, text, rep)
        if kind in ("spec", "finding"):
            check_warnings_doc(rel, text, rep)
            cited.append(text)
        if rel.startswith(WIKI):
            check_wiki(rel, text, ctx, rep)
    for rel in link_mds:
        check_table_cells(rel, texts[rel], rep)
    for rel in mds:
        if is_spec(rel, texts[rel]) or rel.startswith(("docs/findings/", "docs/plans/")):
            check_totals(rel, texts[rel], rep)
    if "docs/specs/README.md" in texts:
        check_map_rows("docs/specs/README.md", texts["docs/specs/README.md"], ctx, rep)
    if "docs/plans/README.md" in texts:
        check_plans_index("docs/plans/README.md", texts["docs/plans/README.md"], ctx, rep)
    if "docs/adrs/README.md" in texts:
        check_index_numbers("docs/adrs/README.md", texts["docs/adrs/README.md"], ctx["tracked"], "adrs", rep)
    for rel in link_mds:
        check_links(rel, texts[rel], ctx, rep)
    entries = {rel: texts[rel] for rel in mds
               if RE_BACKLOG_ENTRY.fullmatch(rel) and os.path.basename(rel) != backlog.INDEX}
    for rel, text in entries.items():
        check_backlog_entry(rel, text, ctx, rep)
    if backlog.ARCHIVE in texts:
        check_backlog_archive(texts[backlog.ARCHIVE], entries, rep)
    parsed = check_mermaid([(rel, n, body) for rel in mds if rel.startswith("docs/")
                            for n, body in mermaid_blocks(texts[rel])], cache_root or root, rep)
    check_mermaid_render(parsed, cache_root or root, rep)
    check_quirks(root, rep)
    check_illustrations(root, rep)
    check_export_tests(root, rep)
    check_widgets(root, rep)
    # W3: a symbol is cited when its name appears in some spec or finding
    # (one pass over the corpus: the names are [A-Za-z0-9_]+, so a word-set lookup equals the
    # bounded regex search; a name with another character falls back to the search)
    corpus = "\n".join(cited)
    words = set(re.findall(r"[A-Za-z0-9_]+", corpus))
    for name, (_, _, line) in sorted(ctx["symbols"].items(), key=lambda kv: kv[1][2]):
        rep.count("W3")
        if re.fullmatch(r"[A-Za-z0-9_]+", name):
            found = name in words
        else:
            found = re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", corpus)
        if not found:
            rep.warn("W3", "re/symbols.csv", line, f"{name} is cited by no doc")
    return rep


QUIRKS_INDEX = "docs/specs/quirks/README.md"


def check_quirks(root, rep):
    """E18: run `tools/quirks.py check` on root (about 0.2 s); each `quirks:` line is one error."""
    if not os.path.isfile(os.path.join(root, QUIRKS_INDEX)):
        return
    text = read_text(root, QUIRKS_INDEX)
    end = text.find("\n---\n", 4) if text.startswith("---\n") else -1
    off = text[:end + 5].count("\n") if end > 0 else 0   # quirks.py numbers lines after the front matter
    tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quirks.py")
    out = subprocess.run([sys.executable, "-I", tool, "--root", root, "check"],
                         capture_output=True, text=True)
    m = re.search(r"^SUMMARY entries=(\d+)", out.stdout, re.M)
    rep.count("E18", int(m.group(1)) if m else 1)
    for line in out.stdout.splitlines():
        if line.startswith("quirks: "):
            rest = line[len("quirks: "):]
            lm = re.match(r"(\d+): (.*)", rest)
            rep.err("E18", QUIRKS_INDEX, int(lm.group(1)) + off if lm else 1, lm.group(2) if lm else rest)
    if not m or (out.returncode and not rep.errors.get("E18")):
        rep.err("E18", QUIRKS_INDEX, 1, f"tools/quirks.py check failed (exit {out.returncode}): "
                f"{(out.stderr or out.stdout).strip()[-200:]}")


def check_illustrations(root, rep):
    """E19: run `tools/site_build.py check` on root's docs/ (about 0.2 s); each `ILLUSTRATION` line is one error."""
    tool = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_build.py")
    out = subprocess.run([sys.executable, "-I", tool, "check", os.path.join(root, "docs")],
                         capture_output=True, text=True)
    m = re.search(r"^CHECK illustrations: (\d+) blocks", out.stdout, re.M)
    rep.count("E19", int(m.group(1)) if m else 1)
    for line in out.stdout.splitlines():
        lm = re.match(r"ILLUSTRATION (\S+?):(\d+): (.*)", line)
        if lm:
            rep.err("E19", "docs/" + lm.group(1), int(lm.group(2)), lm.group(3))
    if not m or (out.returncode and not rep.errors.get("E19")):
        rep.err("E19", "tools/site_build.py", 1, f"site_build.py check failed (exit {out.returncode}): "
                f"{(out.stderr or out.stdout).strip()[-200:]}")


def check_export_tests(root, rep):
    """E20: run tools/test_export_check.py and tools/test_export_build.py from this gate's own tools/ directory."""
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("export_check", "export_build", "export_widgets"):
        tool = os.path.join(here, f"test_{name}.py")
        if not os.path.isfile(tool):
            continue
        out = subprocess.run([sys.executable, "-I", tool], capture_output=True, text=True)
        m = re.search(rf"^TEST {name}: (\d+) checks, (\d+) failed", out.stdout, re.M)
        rep.count("E20", int(m.group(1)) if m else 1)
        for line in out.stdout.splitlines():
            if line.startswith("FAIL "):
                rep.err("E20", f"tools/test_{name}.py", 1, line[5:])
        if not m or (out.returncode and not rep.errors.get("E20")):
            rep.err("E20", f"tools/test_{name}.py", 1, f"self-tests failed (exit {out.returncode}): "
                    f"{(out.stderr or out.stdout).strip()[-200:]}")


def check_widgets(root, rep):
    """E21 (ADR-0037): run tools/test_widgets.py from this gate's own tools/ directory: each widget.js's `compute`
    against its fixture, which its Python twin writes. Without node the run is skipped with one warning, like E17."""
    here = os.path.dirname(os.path.abspath(__file__))
    tool = os.path.join(here, "test_widgets.py")
    if not os.path.isfile(tool):
        return
    out = subprocess.run([sys.executable, "-I", tool], capture_output=True, text=True)
    m = re.search(r"^TEST widgets: (\d+) checks, (\d+) failed", out.stdout, re.M)
    rep.count("E21", int(m.group(1)) if m else 1)
    for line in out.stdout.splitlines():
        if line.startswith("FAIL "):
            rep.err("E21", "tools/test_widgets.py", 1, line[5:])
        elif line.startswith("SKIP node"):
            rep.warn("E21", "tools/test_widgets.py", 0, "skipped, widget.js not run against its fixtures: " + line[10:].strip())
    if not m or (out.returncode and not rep.errors.get("E21")):
        rep.err("E21", "tools/test_widgets.py", 1, f"self-tests failed (exit {out.returncode}): "
                f"{(out.stderr or out.stdout).strip()[-200:]}")


def staged_snapshot(root, also, dest):
    """Export root's git index into dest, then overlay the working-tree copies of `also`."""
    subprocess.run(["git", "-C", root, "checkout-index", "-a", "-f", "--prefix=" + dest.rstrip("/") + "/"],
                   check=True, capture_output=True)
    for rel in also:
        rel = os.path.normpath(rel)
        if rel.startswith("..") or os.path.isabs(rel):
            raise ValueError(f"--also path outside the root: {rel}")
        src, dst = os.path.join(root, rel), os.path.join(dest, rel)
        if os.path.isdir(src):
            for dirpath, _, filenames in os.walk(src):
                for f in filenames:
                    r = os.path.relpath(os.path.join(dirpath, f), root)
                    os.makedirs(os.path.dirname(os.path.join(dest, r)), exist_ok=True)
                    shutil.copy2(os.path.join(root, r), os.path.join(dest, r))
        elif os.path.isfile(src):
            os.makedirs(os.path.dirname(dst) or dest, exist_ok=True)
            shutil.copy2(src, dst)
        elif os.path.isfile(dst):
            os.remove(dst)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    help="repository root to check (default: this checkout)")
    ap.add_argument("--no-warnings", action="store_true", help="print warning counts only")
    ap.add_argument("--full", nargs="?", const="default", metavar="TOOL[,TOOL]",
                    help="also run the survey baselines (all but opt-in; or the named ones; or 'all')")
    ap.add_argument("--require-workspace", action="store_true",
                    help="with --full, fail when workspace/ is absent instead of skipping")
    ap.add_argument("--staged", action="store_true",
                    help="check the git index (plus --also paths) instead of the working tree")
    ap.add_argument("--also", nargs="+", action="extend", default=[], metavar="PATH",
                    help="with --staged: working-tree paths to overlay on the index (a chained git add); "
                         "repeatable, `--also a --also b` and `--also a b` are the same")
    args = ap.parse_args(argv)
    if args.also and not args.staged:
        ap.error("--also needs --staged")
    if args.staged and args.full is not None:
        ap.error("--staged checks the fast tier only; run --full separately")
    t0 = time.monotonic()
    if args.staged:
        with tempfile.TemporaryDirectory(prefix="gate-staged-") as tmp:
            try:
                staged_snapshot(os.path.abspath(args.root), args.also, tmp)
            except (OSError, ValueError, subprocess.CalledProcessError) as e:
                print(f"gate --staged: cannot build the snapshot: {e}", file=sys.stderr)
                return 2
            rep = run_gate(tmp, cache_root=os.path.abspath(args.root))
    else:
        rep = run_gate(os.path.abspath(args.root))
    for rule, desc in RULES:
        is_err = rule.startswith("E") and rule not in DEMOTED
        bucket = rep.errors if is_err else rep.warnings
        n = len(bucket.get(rule, []))
        word = "errors" if is_err else "warnings"
        status = ("FAIL" if n else "ok") if is_err else ("warn" if n else "ok")
        if is_err and not n and rep.warnings.get(rule):
            status = "skip"
        print(f"{rule:3} {status:4} {desc}: {rep.checked.get(rule, 0)} checked, {n} {word}")
    nerr = sum(len(v) for v in rep.errors.values())
    nwarn = sum(len(v) for v in rep.warnings.values())
    if nwarn and not args.no_warnings:
        print("\nWarnings:")
        for rule, _ in RULES:
            for msg in rep.warnings.get(rule, []):
                print("  " + msg)
    if nerr:
        print("\nErrors:")
        for rule, _ in RULES:
            for msg in rep.errors.get(rule, []):
                print("  " + msg)
    dt = time.monotonic() - t0
    print(f"\ngate fast tier: {'RED' if nerr else 'GREEN'}, {nerr} errors, {nwarn} warnings, {dt:.2f} s")
    if args.full is not None:
        nerr += run_full(os.path.abspath(args.root), args.full, args.require_workspace)
    elif args.require_workspace:
        print("--require-workspace has no effect without --full", file=sys.stderr)
    return 1 if nerr else 0


if __name__ == "__main__":
    sys.exit(main())
