#!/usr/bin/env python3
"""Survey of audio MPQ archives and Sounds / MonSounds / SoundEnviron tables (Plan 0081 Phase 1).

Usage:
  python3 -I tools/audio_survey.py <merged-root> <mpq-root> [--game-exe PATH]

Scans ONLY `<merged-root>/data/global/sfx/` and `<mpq-root>/{d2sfx,d2speech,d2music,d2xmusic,d2xtalk}/`,
verifies every `.wav` reference in `Sounds.txt` and `SoundEnviron.txt` and every sound foreign key
in `MonSounds.txt` and `SoundEnviron.txt`, checks `sounds.bin` (`4699 x 2 B`) and `monsounds.bin`
(`141 x 148 B`), and ends with a deterministic `SURVEY audio ... errors=0` line for `tools/gate.py`.
"""
import argparse
import collections
import csv
import hashlib
import os
import struct
import sys

AUDIO_MPQS = ("d2sfx", "d2speech", "d2music", "d2xmusic", "d2xtalk")
SEARCH_PREFIXES = ("", "data/global/sfx/", "data/local/sfx/", "data/global/music/")
SOUNDENV_ID_COLS = ("Song", "Day Ambience", "Night Ambience", "Day Event", "Night Event")
MONSOUNDS_SOUND_COLS = (
    "Attack1", "Weapon1", "Attack2", "Weapon2", "HitSound", "DeathSound",
    "Skill1", "Skill2", "Skill3", "Skill4", "Footstep", "FootstepLayer",
    "Neutral", "Init", "Taunt", "Flee",
)


def _find_case_insensitive(directory: str, filename: str) -> str:
    low = filename.lower()
    for entry in sorted(os.listdir(directory)):
        if entry.lower() == low:
            return os.path.join(directory, entry)
    raise FileNotFoundError(f"{filename} not found in {directory}")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _walk_tree(root: str, rel_base: str) -> dict:
    """Return {lower_posix_relpath: full_path} for all files under root."""
    out = {}
    if not os.path.isdir(root):
        raise FileNotFoundError(f"directory not found: {root}")
    for dp, dns, fns in os.walk(root):
        dns.sort()
        for fn in sorted(fns):
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, rel_base).replace("\\", "/").lower()
            out[rel] = full
    return out


def check_pe_symbol_section(game_exe_path: str, va: int) -> dict:
    """Inspect PE32 section headers of Game.exe to classify a virtual address."""
    with open(game_exe_path, "rb") as f:
        hdr = f.read(0x1000)
    pe_off = struct.unpack_from("<I", hdr, 0x3C)[0]
    if hdr[pe_off:pe_off + 4] != b"PE\x00\x00":
        raise ValueError("not a PE executable")
    num_sec = struct.unpack_from("<H", hdr, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", hdr, pe_off + 20)[0]
    image_base = struct.unpack_from("<I", hdr, pe_off + 24 + 28)[0]
    sec_off = pe_off + 24 + opt_sz
    for i in range(num_sec):
        o = sec_off + i * 40
        name = hdr[o:o + 8].rstrip(b"\x00").decode("ascii", "replace")
        vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", hdr, o + 8)
        va_start = image_base + vaddr
        va_virt_end = va_start + vsize
        va_raw_end = va_start + rsize
        if va_start <= va < va_virt_end:
            return {
                "section": name,
                "va_start": va_start,
                "va_raw_end": va_raw_end,
                "va_virt_end": va_virt_end,
                "in_initialized_raw": va < va_raw_end,
                "offset_past_raw_end": max(0, va - va_raw_end),
            }
    return {"section": None, "in_initialized_raw": False}


def survey_audio(merged_root: str, mpq_root: str) -> dict:
    errors = []

    # 1. Scan merged/data/global/sfx and the 5 extracted audio MPQs
    merged_sfx_dir = os.path.join(merged_root, "data", "global", "sfx")
    sources = {"merged": _walk_tree(merged_sfx_dir, merged_root)}
    for mpq in AUDIO_MPQS:
        sources[mpq] = _walk_tree(os.path.join(mpq_root, mpq), os.path.join(mpq_root, mpq))

    ext_counts = {}
    for name, files in sources.items():
        c = collections.Counter(os.path.splitext(p)[1] for p in files)
        ext_counts[name] = c
        expected = {".wav", ".bik"} if name == "d2music" else {".wav"}
        unexpected = set(c) - expected
        if unexpected:
            errors.append(f"unexpected extensions in {name}: {sorted(unexpected)}")

    # Overlaps across the 6 trees
    src_names = ("merged",) + AUDIO_MPQS
    overlap_pairs = []
    overlap_same = 0
    overlap_diff = 0
    for i in range(len(src_names)):
        for j in range(i + 1, len(src_names)):
            s1, s2 = src_names[i], src_names[j]
            common = sorted(set(sources[s1]) & set(sources[s2]))
            for p in common:
                same = _sha256_file(sources[s1][p]) == _sha256_file(sources[s2][p])
                if same:
                    overlap_same += 1
                else:
                    overlap_diff += 1
                overlap_pairs.append((s1, s2, p, same))

    all_wav_paths = set()
    for files in sources.values():
        for p in files:
            if p.endswith(".wav"):
                all_wav_paths.add(p)

    # 2. Load Sounds.txt and sounds.bin
    excel_dir = os.path.join(merged_root, "data", "global", "excel")
    sounds_txt_path = _find_case_insensitive(excel_dir, "sounds.txt")
    with open(sounds_txt_path, "r", newline="", encoding="latin-1") as f:
        sounds_rows = list(csv.DictReader(f, delimiter="\t"))

    sounds_bin_path = _find_case_insensitive(excel_dir, "sounds.bin")
    with open(sounds_bin_path, "rb") as f:
        sbin = f.read()
    if len(sbin) < 4:
        errors.append("sounds.bin too short")
        sounds_bin_rows = 0
    else:
        sounds_bin_rows = struct.unpack_from("<I", sbin, 0)[0]
        if len(sbin) != 4 + sounds_bin_rows * 2:
            errors.append(f"sounds.bin size mismatch: {len(sbin)} != {4 + sounds_bin_rows * 2}")
        elif sounds_bin_rows != len(sounds_rows):
            errors.append(f"sounds.bin count {sounds_bin_rows} != Sounds.txt {len(sounds_rows)}")
        else:
            vals = struct.unpack_from(f"<{sounds_bin_rows}H", sbin, 4)
            if any(v != i for i, v in enumerate(vals)):
                errors.append("sounds.bin values are not 0..N-1")

    # Resolve every Sounds.txt FileName
    pref_hits = collections.Counter()
    archive_hits = collections.Counter()
    sounds_none_wav = 0
    sounds_missing_wav = 0
    sounds_multi_prefix = 0
    referenced_wavs = set()
    row_resolved_state = []  # "ok", "none", "missing"

    for row in sounds_rows:
        fn = row["FileName"].strip().replace("\\", "/").lower()
        matches = []
        for pref in SEARCH_PREFIXES:
            cand = pref + fn
            hits = [src for src in src_names if cand in sources[src]]
            if hits:
                matches.append((pref, cand, hits))
        if len(matches) > 1:
            sounds_multi_prefix += 1
            errors.append(f"multi-prefix match for {row['Sound']}: {fn}")
        if matches:
            pref, cand, hits = matches[0]
            pref_hits[pref] += 1
            archive_hits["+".join(sorted(hits))] += 1
            referenced_wavs.add(cand)
            row_resolved_state.append("ok")
        elif fn == "none.wav":
            sounds_none_wav += 1
            row_resolved_state.append("none")
        else:
            sounds_missing_wav += 1
            row_resolved_state.append("missing")

    # Group Size checks
    sounds_groups = 0
    sounds_group_overlaps = 0
    sounds_group_oob = 0
    for i, row in enumerate(sounds_rows):
        gs = int(row["Group Size"].strip())
        if gs > 0:
            sounds_groups += 1
            if i + gs > len(sounds_rows):
                sounds_group_oob += 1
                errors.append(f"Group Size out of bounds at row {i} ({row['Sound']}): {gs}")
            for j in range(i + 1, min(i + gs, len(sounds_rows))):
                if int(sounds_rows[j]["Group Size"].strip()) > 0:
                    sounds_group_overlaps += 1

    unused_wav = len(all_wav_paths - referenced_wavs)

    # 3. SoundEnviron.txt
    se_txt_path = _find_case_insensitive(excel_dir, "soundenviron.txt")
    with open(se_txt_path, "r", newline="", encoding="latin-1") as f:
        se_rows = list(csv.DictReader(f, delimiter="\t"))

    se_nz = collections.Counter()
    se_fk_bad = 0
    for r_idx, row in enumerate(se_rows):
        for col in SOUNDENV_ID_COLS:
            val = int(row[col].strip())
            if val == 0:
                continue
            if val < 0 or val >= len(sounds_rows):
                se_fk_bad += 1
                errors.append(f"SoundEnviron row {r_idx} {col}={val} out of range")
            else:
                se_nz[col] += 1
                if row_resolved_state[val] != "ok":
                    se_fk_bad += 1
                    errors.append(f"SoundEnviron row {r_idx} {col}={val} unresolved ({row_resolved_state[val]})")

    # 4. MonSounds.txt and monsounds.bin
    ms_txt_path = _find_case_insensitive(excel_dir, "monsounds.txt")
    with open(ms_txt_path, "r", newline="", encoding="latin-1") as f:
        ms_rows = list(csv.DictReader(f, delimiter="\t"))

    ms_bin_path = _find_case_insensitive(excel_dir, "monsounds.bin")
    with open(ms_bin_path, "rb") as f:
        mbin = f.read()
    if len(mbin) < 4:
        errors.append("monsounds.bin too short")
        ms_bin_rows = 0
    else:
        ms_bin_rows = struct.unpack_from("<I", mbin, 0)[0]
        if len(mbin) != 4 + ms_bin_rows * 148:
            errors.append(f"monsounds.bin size mismatch: {len(mbin)} != {4 + ms_bin_rows * 148}")
        elif ms_bin_rows != len(ms_rows):
            errors.append(f"monsounds.bin count {ms_bin_rows} != MonSounds.txt {len(ms_rows)}")

    sound_by_name = {
        r["Sound"].strip().lower(): i
        for i, r in enumerate(sounds_rows)
        if r["Sound"].strip()
    }
    ms_refs = 0
    ms_refs_wav_ok = 0
    ms_refs_none_wav = 0
    ms_refs_missing_wav = 0
    ms_fk_bad = 0
    for r_idx, row in enumerate(ms_rows):
        for col in MONSOUNDS_SOUND_COLS:
            val = row[col].strip()
            if not val:
                continue
            ms_refs += 1
            sid = sound_by_name.get(val.lower())
            if sid is None:
                ms_fk_bad += 1
                errors.append(f"MonSounds row {r_idx} {col}={val!r} unknown sound")
            else:
                st = row_resolved_state[sid]
                if st == "ok":
                    ms_refs_wav_ok += 1
                elif st == "none":
                    ms_refs_none_wav += 1
                else:
                    ms_refs_missing_wav += 1

    return {
        "counts": {
            "merged_sfx_wav": ext_counts["merged"][".wav"],
            "d2sfx_wav": ext_counts["d2sfx"][".wav"],
            "d2speech_wav": ext_counts["d2speech"][".wav"],
            "d2music_wav": ext_counts["d2music"][".wav"],
            "d2music_bik": ext_counts["d2music"][".bik"],
            "d2xmusic_wav": ext_counts["d2xmusic"][".wav"],
            "d2xtalk_wav": ext_counts["d2xtalk"][".wav"],
            "unique_wav": len(all_wav_paths),
            "overlap_pairs": len(overlap_pairs),
            "overlap_same": overlap_same,
            "overlap_diff": overlap_diff,
            "sounds_rows": len(sounds_rows),
            "sounds_bin_rows": sounds_bin_rows,
            "sounds_resolved": sum(pref_hits.values()),
            "sounds_pref_global_sfx": pref_hits["data/global/sfx/"],
            "sounds_pref_local_sfx": pref_hits["data/local/sfx/"],
            "sounds_pref_global_music": pref_hits["data/global/music/"],
            "sounds_hit_d2sfx": archive_hits["d2sfx"],
            "sounds_hit_merged": archive_hits["merged"],
            "sounds_hit_d2sfx_merged": archive_hits["d2sfx+merged"],
            "sounds_hit_d2speech": archive_hits["d2speech"],
            "sounds_hit_d2xtalk": archive_hits["d2xtalk"],
            "sounds_hit_d2speech_d2xtalk": archive_hits["d2speech+d2xtalk"],
            "sounds_hit_d2music": archive_hits["d2music"],
            "sounds_hit_d2xmusic": archive_hits["d2xmusic"],
            "sounds_none_wav": sounds_none_wav,
            "sounds_missing_wav": sounds_missing_wav,
            "sounds_multi_prefix": sounds_multi_prefix,
            "sounds_groups": sounds_groups,
            "sounds_group_overlaps": sounds_group_overlaps,
            "sounds_group_oob": sounds_group_oob,
            "unused_wav": unused_wav,
            "soundenv_rows": len(se_rows),
            "soundenv_song_nz": se_nz["Song"],
            "soundenv_amb_day_nz": se_nz["Day Ambience"],
            "soundenv_amb_night_nz": se_nz["Night Ambience"],
            "soundenv_ev_day_nz": se_nz["Day Event"],
            "soundenv_ev_night_nz": se_nz["Night Event"],
            "soundenv_fk_bad": se_fk_bad,
            "monsounds_rows": len(ms_rows),
            "monsounds_bin_rows": ms_bin_rows,
            "monsounds_refs": ms_refs,
            "monsounds_refs_wav_ok": ms_refs_wav_ok,
            "monsounds_refs_none_wav": ms_refs_none_wav,
            "monsounds_refs_missing_wav": ms_refs_missing_wav,
            "monsounds_fk_bad": ms_fk_bad,
            "errors": len(errors),
        },
        "overlap_pairs": overlap_pairs,
        "errors": errors,
    }


def format_survey_line(counts: dict) -> str:
    parts = [f"{k}={v}" for k, v in counts.items()]
    return "SURVEY audio " + " ".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Survey audio MPQs and Sounds/MonSounds/SoundEnviron tables.")
    ap.add_argument("merged_root", help="Path to workspace/merged")
    ap.add_argument("mpq_root", help="Path to workspace/mpq")
    ap.add_argument("--game-exe", help="Optional path to Game.exe to check g_SoundsTable@0x007BC9A0 section")
    args = ap.parse_args(argv)

    res = survey_audio(args.merged_root, args.mpq_root)
    if args.game_exe:
        info = check_pe_symbol_section(args.game_exe, 0x007BC9A0)
        print(
            f"PE g_SoundsTable@0x007BC9A0: section={info['section']} "
            f"in_initialized_raw={info['in_initialized_raw']} "
            f"offset_past_raw_end=0x{info.get('offset_past_raw_end', 0):X}"
        )
    for err in res["errors"]:
        print(f"ERROR: {err}", file=sys.stderr)
    print(format_survey_line(res["counts"]))
    return 1 if res["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
