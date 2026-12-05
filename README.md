# Copas-Skill

Python CLI helpers and agent skills for localizing visual novels and books with [CopasTool](https://github.com/atho64/copastool). Primary language pair: Japanese -> Indonesian (`ja-id`), with mechanical profiles for English -> Indonesian (`en-id`) and Japanese -> English (`ja-en`).

| Folder | Scope |
|---|---|
| [`Copas-Translate-Skill/`](Copas-Translate-Skill/) | Full-script exploration, pre-translation approval gates, parallel translation bundles, human co-pilot worksheets, mechanical QA, and multi-pass review for `.copas`/`.copas.zip`, VNTP JSON, EPUB, and Luca TXT. Uses Python `>= 3.10` stdlib (`beautifulsoup4` + `lxml` optional for raw EPUB). |
| [`Copas-Reverse-Skill/`](Copas-Reverse-Skill/) | Engine detection, scenario extraction, fixed-slot or structure-aware injection, and byte-range patch verification across 29+ VN engines plus CopasTool's native Artemis PFS/AST and Kirikiri XP3/PSB routes. |

Copy or symlink either skill folder into your agent's skills directory (for example `~/.agents/skills/` or `~/.claude/skills/`).

## How the pipeline works

1. **Full-script exploration (`explore`)**: scans all workable lines for speakers, Japanese 1P/2P pronouns, politeness shifts, pairwise address forms, and repeated callbacks, then splits 100% of the script into ~1,000-line chunks for parallel reading. `explore validate` rejects incomplete coverage before `explore merge` writes `CATATAN_CERITA.md` and `scene_briefs.json`.
2. **Cross-batch continuity (`scene_briefs.json`)**: `explore merge` chains each chunk's `exit_state` into a rolling `story_so_far` recap and propagates late-story identity reveals across all chapters. `batch bundle`, `batch read`, and `review rules` attach the matching slice automatically.
3. **Pre-translation approval gate (`state propose` / `state approve`)**: after exploration, the project locks in `conventions=pending`. `batch split`, `batch bundle`, and `batch write` block mass translation until you review the full story summary, pronoun/address matrix, and `VOICE_PREVIEW.md`, then run `state approve`.
4. **Human co-pilot tools (`copilot` + `state lock-lines`)**: supports chapter/wave checkpoints (`copilot checkpoint`), wordplay and nuance triage (`uncertain_*.jsonl` -> `HUMAN_QUESTIONS.md` -> `copilot resolve`), and plain Markdown scene worksheets (`copilot export-sheet` / `import-sheet`). Lines edited or chosen by the user are marked `human_locked` and recorded in `provenance.jsonl` so later polish or review passes cannot overwrite them.
5. **Structural and glossary checks (`batch`, `verify`, `scan`, `audit`)**: enforces 1:1 `line_num` order, exact speaker name forms, markup/placeholder preservation (`<i>`, `[ruby]`, `{0}`, `%s`, `\n`, trailing spaces), optional textbox width and `CP932` byte checks (`state limit`), VNDB cast import (`glossary vndb`), and lossless `.copas`/`.copas.zip` metadata (`custom_index`, `custom_sources/`, saved prompts).
6. **Multi-role review (`review`)**: runs a monolingual Blind Reader (target text only, without source) before Reviewer, deterministic `pre` checks, Challenger, and Consistency Auditor. Pass `--human-gate` to `review final` to hold all `A/B/C/D` findings in `review_ALL.md` for manual selection via `review pick`.

## Starter prompts (`.copas` / `.copas.zip`)

### Mode H (Human co-pilot, wave checkpoints + full review gate)

```text
Pakai skill Copas-Translate-Skill dengan Mode H untuk menerjemahkan "[path/ke/project.copas]" ([Jepang -> Indonesia], VNDB: "[vXXXX atau judul VN]").
Jalankan Phase 0 dulu: ambil cast dari VNDB (`glossary vndb --max-spoiler 2`), eksplorasi 100% seluruh skrip (`explore scan -> split -> validate -> merge --propose --mode H`), lalu tampilkan ringkasan utuh seluruh cerita (tanpa sensor spoiler), matriks kata ganti/sapaan dinamis, serta `VOICE_PREVIEW.md` (15-25 baris) untuk saya ACC (`state approve --mode H --policy review_gate=human`).
Terjemahkan per gelombang/bab: setiap selesai satu gelombang, buat `WAVE_CHECKPOINT.md` + `HUMAN_QUESTIONS.md` (`copilot checkpoint`) untuk istilah baru dan baris plesetan/lagu/ambigu agar saya putuskan (`copilot resolve`). Setelah semua gelombang selesai dan lolos QA (`verify`, `scan --mode all`, `audit`, `glossary lint`), jalankan Adversarial Review dengan `--human-gate` supaya semua temuan `A/B/C/D` masuk `review_ALL.md` untuk saya `pick` sebelum diekspor (`export --format copas-zip`).
```

### Mode A (Approve story & conventions upfront, then translate)

```text
Pakai skill Copas-Translate-Skill untuk menerjemahkan "[path/ke/project.copas]" dari awal sampai selesai ([Jepang -> Indonesia], VNDB: "[vXXXX atau judul VN]").
Jalankan Phase 0 dulu: ambil cast dari VNDB (`glossary vndb --max-spoiler 2`), eksplorasi 100% seluruh skrip (`explore scan -> split -> validate -> merge --propose --mode A`) untuk menyusun `glossary.locked.json`, `CATATAN_CERITA.md`, `scene_briefs.json`, `STYLE_GUIDE.md`, dan `VOICE_PREVIEW.md` (15-25 baris), lalu tampilkan ringkasan utuh seluruh cerita, matriks kata ganti/sapaan, dan contoh dialognya untuk saya ACC dulu.
Setelah saya ACC (`state approve`), terjemahkan seluruhnya sampai lolos QA (`verify`, `scan --mode all`, `audit`, `glossary lint`), jalankan Adversarial Review (`review --mode slim`), tampilkan `review_ALL.md` untuk saya `pick`, lalu ekspor ke `.zip` berisi `.copas` saja (`export --format copas-zip`).
```

### QA & review only (already translated `.copas`)

```text
Pakai skill Copas-Translate-Skill untuk QA dan review saja pada "[path/ke/project.copas]" yang sudah diterjemahkan ([Jepang -> Indonesia], VNDB opsional: "[vXXXX atau judul VN]").
Ambil glosarium dari proyek (`glossary from-project`, opsional `glossary vndb --max-spoiler 2 --merge`), eksplorasi 100% skrip (`explore`) dan ekstrak preseden terjemahan (`precedents`) untuk menyusun `CATATAN_CERITA.md` + `scene_briefs.json`, jalankan QA (`verify`, `scan --mode all`, `audit`, `glossary lint`), lanjutkan Adversarial Review (`review --mode slim --human-gate`), tampilkan `review_ALL.md` untuk saya `pick`, verifikasi ulang (`verify`, `audit`), lalu ekspor ke `.zip` berisi `.copas` saja (`export --format copas-zip`).
```

## Running tests

From inside either skill folder:
```bash
python -B -m unittest discover -s tests -v
```

Tested against CopasTool `0.1.14-beta.4`.
