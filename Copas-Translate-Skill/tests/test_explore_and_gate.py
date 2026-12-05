"""Tests for 100% full-script story exploration, cross-subagent continuity, and approval gates."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from cstl_translate import batch, copilot, cstl_io, explore, progress, review, scan, state, verify


class ExploreAndGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cstl_exp_")
        self.root = Path(self.temp.name)
        self.project = self.root / "project.copas"
        self.locked = self.root / "glossary.locked.json"
        self.env = dict(
            os.environ,
            PYTHONPATH=str(SCRIPTS),
            PYTHONIOENCODING="utf-8",
            PYTHONDONTWRITEBYTECODE="1",
        )

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, module: str, *args, check: bool = True):
        res = subprocess.run(
            [sys.executable, "-B", "-m", f"cstl_translate.{module}", *map(str, args)],
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if check:
            self.assertEqual(res.returncode, 0, res.stderr + "\n" + res.stdout)
        return res

    def _build_ja_vn(self):
        data = cstl_io.build_minimal_cstl("StarlightVN", source_lang="Japanese", target_lang="Indonesian")
        data["file_order"] = ["ch1.json", "ch2.json"]
        lines = [
            {"line_num": 1, "file": "ch1.json", "name": "？？？", "message": "「ずっとここで待ってるから」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 2, "file": "ch1.json", "name": None, "message": "星見台の風が吹いた。", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 3, "file": "ch1.json", "name": "麦", "message": "「俺はスピカさんを探していたんだぜ」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 4, "file": "ch1.json", "name": "スピカ", "message": "「私は星見台へ行きます」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 5, "file": "ch1.json", "name": "スピカ", "message": "「あなたも一緒に行きますか？」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 6, "file": "ch1.json", "name": "スピカ", "message": "「ここはとても静かですね」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 7, "file": "ch1.json", "name": "スピカ", "message": "「先生もそう言っていました」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 8, "file": "ch1.json", "name": "麦", "message": "「ああ、スピカさんの言う通りだな」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 9, "file": "ch1.json", "name": "神楽坂", "message": "「星見台の鍵はここにある」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 10, "file": "ch1.json", "name": None, "message": "二人は歩き出した。", "trans_name": None, "trans_message": None, "is_translated": False},
            # Chapter 2: relationship shift (Mugi drops -san, Spica drops polite desu/masu) + callback to #1
            {"line_num": 11, "file": "ch2.json", "name": "麦", "message": "「お前をずっと守るよ、スピカ！」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 12, "file": "ch2.json", "name": "スピカ", "message": "「うん、ありがとう麦！」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 13, "file": "ch2.json", "name": "スピカ", "message": "「あたし、もう迷わないよ」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 14, "file": "ch2.json", "name": "スピカ", "message": "「ずっとここで待ってるから」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 15, "file": "ch2.json", "name": "スピカ", "message": "「星見台でまた会おうね！」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 16, "file": "ch2.json", "name": "麦", "message": "「ああ、約束だぜ、スピカ」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 17, "file": "ch2.json", "name": None, "message": "こうして夏の夜は明けた。", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 18, "file": "ch2.json", "name": "麦", "message": "「行こう、星見台へ」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 19, "file": "ch2.json", "name": "スピカ", "message": "「うん、一緒に行こう！」", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 20, "file": "ch2.json", "name": None, "message": "星見台の空は澄んでいた。", "trans_name": None, "trans_message": None, "is_translated": False},
        ]
        data["lines"] = lines
        cstl_io.save_cstl(str(self.project), data)
        locked = {
            "characters": [
                {"canonical": "麦", "render": "Mugi", "gender": "M", "aliases": ["速川麦"]},
                {"canonical": "スピカ", "render": "Spica", "gender": "F", "aliases": []},
            ],
            "terms": [],
        }
        self.locked.write_text(json.dumps(locked, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def test_mechanical_scan_ja_and_en_signals(self):
        self._build_ja_vn()
        scan_json = self.root / "scan.json"
        dossier_md = self.root / "SCAN.md"
        self.run_cli("explore", "scan", self.project, "--locked", self.locked, "--out", scan_json, "--dossier", dossier_md)

        rep = json.loads(scan_json.read_text(encoding="utf-8"))
        self.assertEqual(rep["overview"]["total_workable_lines"], 20)
        by_spk = {s["name"]: s for s in rep["speakers"]}
        self.assertIn("俺", by_spk["麦"]["speech_profile"]["first_person"])
        self.assertIn("お前", by_spk["麦"]["speech_profile"]["second_person"])
        self.assertIn("私", by_spk["スピカ"]["speech_profile"]["first_person"])
        self.assertTrue(by_spk["？？？"]["is_mystery"])

        # Pairwise address graph catches Mugi -> Spica (both スピカさん and スピカ yobisute)
        mugi_spica = next(p for p in rep["pair_graph"] if p["speaker"] == "麦" and p["addressee"] == "スピカ")
        self.assertIn("スピカさん", mugi_spica["forms"])
        self.assertTrue(any("yobisute" in k for k in mugi_spica["forms"]))

        # Cross-file register shift & unconfirmed kanji speaker reading & cross-file callback
        amb = rep["ambiguities"]
        self.assertTrue(any(r["speaker"] == "スピカ" for r in amb["register_shifts"]))
        self.assertTrue(any(u["speaker"] == "神楽坂" for u in amb["unconfirmed_speaker_readings"]))
        self.assertTrue(any(cb["line_nums"] == [1, 14] for cb in rep["callbacks"]))
        self.assertTrue(any(t["token"] == "星見台" for t in rep["unlisted_terms"]))
        self.assertIn("Pairwise Address Graph", dossier_md.read_text(encoding="utf-8"))

        # English project check
        en_proj = self.root / "en.copas"
        en_data = cstl_io.build_minimal_cstl("EnBook", source_lang="English", target_lang="Indonesian")
        en_data["lines"] = [
            {"line_num": 1, "file": "p1.json", "name": "Claire", "message": "I don't think Mr. Vance is at Ravenswood.", "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 2, "file": "p1.json", "name": "Vance", "message": "Ravenswood remains closed, Miss Claire.", "trans_name": None, "trans_message": None, "is_translated": False},
        ]
        cstl_io.save_cstl(str(en_proj), en_data)
        en_rep = explore.scan_project(str(en_proj))
        claire = next(s for s in en_rep["speakers"] if s["name"] == "Claire")
        self.assertGreater(claire["speech_profile"]["contraction_ratio"], 0.5)
        self.assertIn("Mr. Vance", claire["speech_profile"]["titles_used"])

    def test_full_map_reduce_continuity_and_approval_gate(self):
        self._build_ja_vn()
        exp_dir = self.root / "explore"

        # 1. Split 100% of 20 lines into 2 file-aligned chunks (target=10 -> ch1=1..10, ch2=11..20)
        self.run_cli("explore", "split", self.project, "--target", "10", "--context", "3", "--locked", self.locked, "--out-dir", exp_dir)
        manifest = json.loads((exp_dir / "_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["groups_count"], 2)
        b1_txt = (exp_dir / "exp_1_bundle.md").read_text(encoding="utf-8")
        b2_txt = (exp_dir / "exp_2_bundle.md").read_text(encoding="utf-8")
        self.assertIn("Global Cast Anchor", b1_txt)
        self.assertIn("Cross-Chapter Echoes / Callbacks", b1_txt)
        self.assertIn("Context Before (End of Group 1", b2_txt)

        # 2. Write Group 1 notes only -> validate MUST fail because Group 2 is missing (not 100%!)
        n1 = exp_dir / "notes_1.json"
        n2 = exp_dir / "notes_2.json"
        n1.write_text(json.dumps({
            "group": 1,
            "first_line": 1,
            "last_line": 10,
            "entry_state": "Flashback voice then windy hill",
            "exit_state": {
                "location": "Path to Hoshimidai",
                "present_characters": ["Mugi", "Spica", "Kagurazaka"],
                "mood": "Curious and polite",
                "open_threads": "Heading up to unlock Hoshimidai together",
            },
            "scenes": [{"file": "ch1.json", "line_range": [1, 10], "pov": "Mugi", "tone": "warm", "summary": "Mugi meets Spica and receives the Hoshimidai key."}],
            "characters": [
                {"name": "麦", "render": "Mugi", "gender": "M", "role": "Protagonist", "voice": "Casual blunt", "pronouns_src": "俺 / あなた", "true_identity": None},
                {"name": "神楽坂", "render": "Kagurazaka", "gender": "M", "role": "Caretaker", "voice": "Calm", "pronouns_src": "", "true_identity": None},
            ],
            "pair_dynamics": [
                {"speaker": "Mugi", "addressee": "Spica", "src_address": "スピカさん", "target_pronouns": "aku / kamu", "honorific": "Spica-san", "line_range": [1, 10], "shift": None, "evidence_line": 3}
            ],
            "terms": [{"src": "星見台", "dst": "Observatorium Bintang", "category": "place", "keep_source": False, "note": "Hilltop spot"}],
            "callbacks": [{"line_num": 1, "quote": "ずっとここで待ってるから", "note": "Childhood vow echoed in ch2 #14"}],
            "traps": [{"line_num": 7, "quote": "先生もそう言っていました", "explanation": "Refers to homeroom teacher mentioned earlier, singular"}],
            "ambiguities": ["Confirm whether 星見台 should be translated or kept as Hoshimidai"],
        }, ensure_ascii=False), encoding="utf-8")

        bad_val = self.run_cli("explore", "validate", self.project, n1, check=False)
        self.assertNotEqual(bad_val.returncode, 0)
        self.assertIn("missing notes for group(s) [2]", bad_val.stdout)

        # 3. Complete Group 2 notes (revealing ??? true identity + address shift + trap on #14) -> 100% valid!
        n2.write_text(json.dumps({
            "group": 2,
            "first_line": 11,
            "last_line": 20,
            "entry_state": "Arriving at Hoshimidai night sky",
            "exit_state": {
                "location": "Hoshimidai summit at dawn",
                "present_characters": ["Mugi", "Spica"],
                "mood": "Intimate, joyful",
                "open_threads": "Promise fulfilled",
            },
            "scenes": [{"file": "ch2.json", "line_range": [11, 20], "pov": "Mugi", "tone": "emotional", "summary": "Confession at Hoshimidai; Spica is revealed as the childhood girl from #1."}],
            "characters": [
                {"name": "？？？", "render": "???", "gender": "F", "role": "Prologue voice", "voice": "Gentle", "pronouns_src": "あたし", "true_identity": "Young Spica from 5 years ago (revealed at #14)"}
            ],
            "pair_dynamics": [
                {"speaker": "Mugi", "addressee": "Spica", "src_address": "お前 / スピカ", "target_pronouns": "aku / kamu", "honorific": "Spica", "line_range": [11, 20], "shift": "Drops -san at #11 after confession", "evidence_line": 11}
            ],
            "terms": [],
            "callbacks": [{"line_num": 14, "quote": "ずっとここで待ってるから", "note": "Must match line #1 word-for-word"}],
            "traps": [{"line_num": 14, "quote": "ずっとここで待ってるから", "explanation": "Spica quotes her childhood vow from #1; keep exact phrasing"}],
            "ambiguities": [],
        }, ensure_ascii=False), encoding="utf-8")

        ok_val = self.run_cli("explore", "validate", self.project, n1, n2)
        self.assertEqual(json.loads(ok_val.stdout)["coverage_pct"], 100.0)

        # 4. Merge with --propose -> locks conventions='pending' and writes CATATAN_CERITA.md + scene_briefs.json
        notes_md = self.root / "CATATAN_CERITA.md"
        briefs_json = self.root / "scene_briefs.json"
        newterms_txt = self.root / "explore_newterms.txt"
        self.run_cli(
            "explore", "merge", self.project, n1, n2,
            "--locked", self.locked,
            "--out-notes", notes_md,
            "--out-briefs", briefs_json,
            "--out-terms", newterms_txt,
            "--propose", "--mode", "A",
            "--policy", "honorifics=keep-jp",
        )
        notes_content = notes_md.read_text(encoding="utf-8")
        self.assertIn("Young Spica from 5 years ago", notes_content)
        self.assertIn("Drops -san at #11", notes_content)
        self.assertIn("Observatorium Bintang", newterms_txt.read_text(encoding="utf-8"))

        # 5. Pre-Translation Gate MUST block batch split / write while status == 'pending'!
        par_dir = self.root / "par"
        blocked_split = self.run_cli("batch", "split", self.project, "--target", "10", "--out-dir", par_dir, check=False)
        self.assertNotEqual(blocked_split.returncode, 0)
        self.assertIn("pending", blocked_split.stderr)

        sample_trans = self.root / "sample_trans.json"
        sample_trans.write_text(json.dumps([
            {"line_num": 1, "trans_name": "???", "trans_message": "\"Aku akan selalu menunggumu di sini.\""}
        ], ensure_ascii=False), encoding="utf-8")
        blocked_write = self.run_cli("batch", "write", self.project, sample_trans, check=False)
        self.assertNotEqual(blocked_write.returncode, 0)
        self.assertIn("pending", blocked_write.stderr)

        # --calibration allows <= 30 lines even while pending (for Phase 3 engine injection check), but rejects > 30
        self.run_cli("batch", "write", self.project, sample_trans, "--calibration")
        oversize = self.root / "oversize.json"
        oversize.write_text(json.dumps(
            [{"line_num": i, "trans_name": "Mugi", "trans_message": f"Tes {i}"} for i in range(1, 35)],
            ensure_ascii=False,
        ), encoding="utf-8")
        blocked_cal = self.run_cli("batch", "write", self.project, oversize, "--calibration", check=False)
        self.assertNotEqual(blocked_cal.returncode, 0)
        self.assertIn("--calibration allows at most 30 lines", blocked_cal.stderr)

        # 6. User approves conventions (`state approve`) -> unlocks split, bundle, and write!
        self.run_cli(
            "state", "approve", self.project,
            "--by", "user", "--mode", "A",
            "--policy", "quotes=double",
            "--note", "Approved full story & voice preview",
        )
        snap = progress.snapshot(str(self.project))
        self.assertEqual(snap["conventions"]["status"], "approved")
        self.assertTrue(snap["conventions"]["explored_100pct"])
        self.assertIn("Conventions: approved [Mode A, by user, 100% explored]", progress.render_plain(snap))

        self.run_cli("batch", "split", self.project, "--target", "10", "--out-dir", par_dir, "--require-approval")
        src_files = sorted(par_dir.glob("grp_*_src.json"))
        self.assertEqual(len(src_files), 2)
        self.run_cli("batch", "bundle", self.project, *src_files, "--locked", self.locked, "--require-approval")

        # Verify Group 2's bundle_2.md automatically received cross-subagent continuity from Group 1 + Group 2 traps (and NOT Group 1's #7 trap!)
        bundle_2 = (par_dir / "bundle_2.md").read_text(encoding="utf-8")
        self.assertIn("## Approved Project Conventions", bundle_2)
        self.assertIn("policy `honorifics`: keep-jp", bundle_2)
        self.assertIn("policy `quotes`: double", bundle_2)
        self.assertIn("### Story So Far (Leading Into This Batch)", bundle_2)
        self.assertIn("Mugi meets Spica and receives the Hoshimidai key", bundle_2)
        self.assertIn("### Handoff State from Previous Subagent", bundle_2)
        self.assertIn("Path to Hoshimidai", bundle_2)
        self.assertIn("Young Spica from 5 years ago", bundle_2)
        self.assertIn("**#14**", bundle_2)
        self.assertNotIn("**#7**", bundle_2)

        # Also verify serial `batch read` and `review rules` attach `scene_brief`!
        pkt = batch.read_context_batch(str(self.project), size=5, offset=9)
        self.assertIn("Story So Far", pkt["scene_brief"])

        # Write remaining translations so we can check `review rules`
        rem_rows = []
        for ln in cstl_io.load_cstl(str(self.project))["lines"]:
            if not ln.get("is_translated"):
                rem_rows.append({
                    "line_num": ln["line_num"],
                    "trans_name": "Mugi" if ln.get("name") else None,
                    "trans_message": f"Kalimat terjemahan baris {ln['line_num']}.",
                })
        rem_file = self.root / "rem.json"
        rem_file.write_text(json.dumps(rem_rows, ensure_ascii=False), encoding="utf-8")
        self.run_cli("batch", "write", self.project, rem_file, "--require-approval")

        rev_groups = self.root / "review" / "groups"
        self.run_cli("batch", "split", self.project, "--stage", "review", "--target", "10", "--prefix", "g", "--out-dir", rev_groups)
        self.run_cli("review", "rules", self.project, "g1", "g2", "--locked", self.locked)
        rules_g2 = json.loads((self.root / "review" / "rules_g2.json").read_text(encoding="utf-8"))
        self.assertIn("Approved Project Conventions", rules_g2["decisions"])
        self.assertIn("Story So Far", rules_g2["scene_brief"])

        # 7. Revoking approval re-locks the gate
        self.run_cli("state", "revoke", self.project, "--note", "Adjusting term")
        relocked = self.run_cli("batch", "write", self.project, sample_trans, check=False)
        self.assertNotEqual(relocked.returncode, 0)

    def test_backward_compatibility_when_conventions_unset(self):
        self._build_ja_vn()
        # Without `propose`, legacy callers work normally, while `--require-approval` enforces Phase 0
        must_fail = self.run_cli("batch", "split", self.project, "--require-approval", check=False)
        self.assertNotEqual(must_fail.returncode, 0)
        ok_legacy = self.run_cli("batch", "split", self.project, "--target", "10")
        self.assertEqual(ok_legacy.returncode, 0)

    def test_qa_hardening_terms_speakers_strays_and_engine_limits(self):
        data = cstl_io.build_minimal_cstl("QAHardVN", source_lang="Japanese", target_lang="Indonesian")
        data["lines"] = [
            # #1: wrong CJK term translation ("bangunan tua" instead of "gedung sekolah lama") + speaker expanded "麦" -> "Hayakawa Mugi"
            {"line_num": 1, "file": "c1.json", "name": "麦", "message": "旧校舎へ行く。",
             "trans_name": "Hayakawa Mugi", "trans_message": "Angin berembus saat pergi ke bangunan tua.", "is_translated": True},
            # #2: grouped speaker OK + locked term OK + normal sentence-initial capital ("Langkah")
            {"line_num": 2, "file": "c1.json", "name": "麦 & スピカ", "message": "旧校舎で待とう。",
             "trans_name": "Mugi & Spica", "trans_message": "Langkah mereka berhenti di gedung sekolah lama.", "is_translated": True},
            # #3: mid-sentence unlisted proper noun ("Kagurazaka") + long 3-line + non-CP932 'é'
            {"line_num": 3, "file": "c1.json", "name": "速川麦", "message": "カフェで話そう。\n二行目。\n三行目。",
             "trans_name": "Mugi", "trans_message": "Dia menemui Kagurazaka di café pinggir jalan yang sangat jauh sekali.\nBaris kedua.\nBaris ketiga.", "is_translated": True},
        ]
        cstl_io.save_cstl(str(self.project), data)
        locked = {
            "characters": [
                {"canonical": "速川麦", "render": "Hayakawa Mugi", "aliases": []},
                {"canonical": "麦", "render": "Mugi", "aliases": []},
                {"canonical": "スピカ", "render": "Spica", "aliases": []},
            ],
            "terms": [
                {"src": "旧校舎", "dst": "gedung sekolah lama", "category": "place"},
            ],
        }
        self.locked.write_text(json.dumps(locked, ensure_ascii=False), encoding="utf-8")

        # 1. verify catches CJK term violation on #1 AND exact speaker form mismatch on #1 and #3 (while #2 grouped passes!)
        issues = verify.verify(str(self.project), str(self.locked))
        self.assertTrue(any(i["kind"] == "term_not_preserved" and i["line_num"] == 1 for i in issues))
        spk_bad = [i["line_num"] for i in issues if i["kind"] == "speaker_not_preserved"]
        self.assertEqual(spk_bad, [1, 3])

        # 2. scan catches CJK term miss on #1 AND ignores sentence-initial "Angin"/"Langkah", while catching mid-sentence "Kagurazaka" on #3!
        srep = scan.scan(str(self.project), str(self.locked), mode="all")
        self.assertEqual(len(srep["terms"]), 1)
        self.assertEqual(srep["terms"][0]["hits"][0]["line_num"], 1)
        stray_words = {w for row in srep["strays"] for w in row["strays"]}
        self.assertIn("Kagurazaka", stray_words)
        self.assertNotIn("Angin", stray_words)
        self.assertNotIn("Langkah", stray_words)

        # 3. state limit + audit catches line_too_long, too_many_lines, and cp932_unencodable ('é')
        self.run_cli("state", "limit", self.project, "--max-line-chars", "45", "--max-lines-per-box", "2", "--cp932-safe")
        card_txt = state.card(str(self.project))
        self.assertIn("max_line_chars", card_txt)

        soft_audit = self.run_cli("audit", self.project, "--json")
        arep = json.loads(soft_audit.stdout)
        self.assertIn("line_too_long", arep)
        self.assertIn("too_many_lines", arep)
        self.assertIn("cp932_unencodable", arep)

        # With --hard-limits (or `state limit --hard`), audit exits 1 and batch validate rejects!
        self.run_cli("state", "limit", self.project, "--hard")
        hard_audit = self.run_cli("audit", self.project, check=False)
        self.assertEqual(hard_audit.returncode, 1)

    def test_human_copilot_questions_worksheets_locks_and_review_human_gate(self):
        data = cstl_io.build_minimal_cstl("CoPilotVN", source_lang="Japanese", target_lang="Indonesian")
        data["lines"] = [
            {"line_num": 1, "file": "c1.json", "name": "麦", "message": "「星だけに、欲しがりだな」",
             "trans_name": "Mugi", "trans_message": "\"Namanya juga bintang, banyak maunya ya.\"", "is_translated": True},
            {"line_num": 2, "file": "c1.json", "name": "スピカ", "message": "「もう、変な冗談！」",
             "trans_name": "Spica", "trans_message": "\"Ih, candaan aneh!\"", "is_translated": True},
            {"line_num": 3, "file": "c1.json", "name": "スピカ", "message": "「<i>約束</i>だよ、麦」",
             "trans_name": None, "trans_message": None, "is_translated": False},
            {"line_num": 4, "file": "c1.json", "name": None, "message": "星空の下で微笑んだ。",
             "trans_name": None, "trans_message": "Tersenyum di bawah langit berbintang.", "is_translated": True},
        ]
        cstl_io.save_cstl(str(self.project), data)

        # 1. Worker uncertain_1.jsonl + newterms_1.txt -> copilot checkpoint & HUMAN_QUESTIONS.md
        par = self.root / "par"
        par.mkdir()
        (par / "newterms_1.txt").write_text("[place] 星見台 = Observatorium Bintang {hilltop}\n", encoding="utf-8")
        (par / "uncertain_1.jsonl").write_text(
            json.dumps({
                "line_num": 1,
                "kind": "pun",
                "question": "Wordplay 星 (star) / 欲しい (want)",
                "options": {
                    "A": "\"Namanya juga bintang, banyak maunya ya.\"",
                    "B": "\"Lihat bintang kok malah jadi kemaruk bintang, sih?\"",
                },
                "chosen": "A",
            }, ensure_ascii=False) + "\n"
            + json.dumps({
                "line_num": 2,
                "kind": "nuance",
                "question": "Playful scolding register",
                "options": {"A": "\"Ih, candaan aneh!\"", "B": "\"Dasar, bercandamu garing!\""},
                "chosen": "A",
            }, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        cp_md = self.root / "WAVE_1.md"
        self.run_cli("copilot", "checkpoint", self.project, "--par-dir", par, "--out", cp_md)
        self.assertIn("Observatorium Bintang", cp_md.read_text(encoding="utf-8"))
        q_md = self.root / "HUMAN_QUESTIONS.md"
        self.assertTrue(q_md.exists())

        # Human chooses option B for Q1 and writes custom Indonesian wording for Q2
        q_edited = q_md.read_text(encoding="utf-8").replace(
            "- **Decision**: `A`", "- **Decision**: `B`", 1
        )
        q_edited = q_edited.replace(
            "- **Decision**: `A`", '- **Decision**: "Astaga, gombalanmu receh banget!"', 1
        )
        q_md.write_text(q_edited, encoding="utf-8")
        self.run_cli("copilot", "resolve", self.project, q_md)

        saved = cstl_io.load_cstl(str(self.project))
        self.assertEqual(saved["lines"][0]["trans_message"], "\"Lihat bintang kok malah jadi kemaruk bintang, sih?\"")
        self.assertEqual(saved["lines"][1]["trans_message"], "\"Astaga, gombalanmu receh banget!\"")
        hl = state.human_locked(state.load(str(self.project)), saved)
        self.assertTrue({1, 2} <= hl)

        # 2. Markdown Worksheet export -> human translates untranslated line #3 (preserving <i> tag & quotes without JSON escaping!) -> import
        sheet = self.root / "scene_sheet.md"
        self.run_cli("copilot", "export-sheet", self.project, "--range", "3-4", "--out", sheet)
        s_txt = sheet.read_text(encoding="utf-8")
        s_txt = s_txt.replace("- **Target Speaker**: \n- **Target Text**:\n```text\n\n```",
                              '- **Target Speaker**: Spica\n- **Target Text**:\n```text\n"Ini <i>janji</i> kita ya, Mugi."\n```')
        sheet.write_text(s_txt, encoding="utf-8")
        self.run_cli("copilot", "import-sheet", self.project, sheet)

        saved2 = cstl_io.load_cstl(str(self.project))
        self.assertTrue(saved2["lines"][2]["is_translated"])
        self.assertEqual(saved2["lines"][2]["trans_name"], "Spica")
        self.assertEqual(saved2["lines"][2]["trans_message"], "\"Ini <i>janji</i> kita ya, Mugi.\"")
        self.assertIn(3, state.human_locked(state.load(str(self.project)), saved2))

        # 3. Permanent human_locked shield blocks AI polish & adversarial overwrite, while allowing --source user!
        pol_attempt = self.root / "pol.json"
        pol_attempt.write_text(json.dumps([
            {"line_num": 1, "polished_text": "\"Kalimat AI yang mencoba menimpa pilihan manusia.\"", "polished_name": "Mugi"}
        ], ensure_ascii=False), encoding="utf-8")
        self.run_cli("polish", "write", self.project, pol_attempt)
        self.assertEqual(cstl_io.load_cstl(str(self.project))["lines"][0]["trans_message"], "\"Lihat bintang kok malah jadi kemaruk bintang, sih?\"")

        adv_attempt = self.root / "adv_fix.json"
        adv_attempt.write_text(json.dumps([
            {"line_num": 2, "trans_message": "\"Kalimat adversarial menimpa manusia.\""}
        ], ensure_ascii=False), encoding="utf-8")
        adv_res = self.run_cli("batch", "apply", self.project, adv_attempt, "--source", "adversarial", check=False)
        self.assertNotEqual(adv_res.returncode, 0)
        self.assertIn("human_locked", adv_res.stdout)

        # 4. Adversarial Review with `--human-gate` routes Category A & B to review_ALL.md instead of auto-applying, and `pick --cats A` selects them!
        rev = self.root / "review"
        self.run_cli("batch", "split", self.project, "--stage", "review", "--target", "10", "--prefix", "g", "--out-dir", rev / "groups")
        (rev / "findings_g1.jsonl").write_text(
            json.dumps({
                "id": "g1-001", "line_num": 4, "category": "A", "severity": 3,
                "offending": "Tersenyum di bawah", "proposed": "Spica tersenyum di bawah",
                "source_evidence": "微笑んだ", "reason": "clarify omitted subject",
            }, ensure_ascii=False) + "\n"
            + json.dumps({
                "id": "g1-002", "line_num": 4, "category": "C", "severity": 2,
                "offending": "langit berbintang", "proposed": "taburan bintang",
                "reason": "stylistic option",
            }, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        self.run_cli("review", "pre", self.project, rev / "findings_g1.jsonl")
        self.run_cli("review", "final", self.project, "g1", "--human-gate")
        # apply_g1.json MUST be empty because --human-gate held A/B for human review!
        self.assertEqual(json.loads((rev / "apply_g1.json").read_text(encoding="utf-8")), [])
        self.run_cli("review", "merge", self.project, "g1")
        rev_all = (rev / "review_ALL.md").read_text(encoding="utf-8")
        self.assertIn("g1-001", rev_all)
        self.assertIn("A/3", rev_all)

        # Human picks only Category A via `--cats A` and applies with `--source user`
        self.run_cli("review", "pick", self.project, "g1", "--cats", "A")
        self.run_cli("batch", "apply", self.project, rev / "apply_pick.json", "--source", "user")
        final_line4 = cstl_io.load_cstl(str(self.project))["lines"][3]["trans_message"]
        self.assertEqual(final_line4, "Spica tersenyum di bawah langit berbintang.")


if __name__ == "__main__":
    unittest.main()
