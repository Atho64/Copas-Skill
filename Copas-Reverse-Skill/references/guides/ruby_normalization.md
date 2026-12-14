# Universal Ruby Text Normalization (Engine <-> VNTP JSON)

Different visual novel engines encode ruby/furigana in incompatible ways—some reverse base/ruby order (`Circus`, `BGI`, `Kirikiri .scn`), some require exact character counts (`Kirikiri .scn`), and some split ruby across AST nodes (`Artemis .ast`) or consecutive script entries (`SiglusEngine`).

To make translation reliable and engine-agnostic, normalize all ruby markup into **one universal canonical format** inside `id_input/*.json` and `.copas`:

```html
<ruby>Teks<rt>Ruby</rt></ruby>
```

## End-to-End Flow

1. **Extract -> Normalize (`id_input/*.json`)**: convert the engine's native ruby into `<ruby>Teks<rt>Ruby</rt></ruby>`.
   ```bash
   $PFX -m copas_reverse.ruby normalize "$WORK/id_input_raw" --engine <engine> --out "$WORK/id_input"
   ```
2. **Translate (`Copas-Translate-Skill`)**:
   - **Phonetic furigana** (kanji pronunciation aid): read `<rt>...</rt>` as reading reference only, and output plain target text **without** `<ruby>...</ruby>`.
   - **Explanatory / semantic / double-meaning ruby** (ateji, gikun, gloss, pun): **preserve** `<ruby>TeksTerjemahan<rt>RubyTerjemahan</rt></ruby>`.
3. **Validate (`vntp validate`)**: `vntp validate --against` automatically allows phonetic `<ruby>/<rt>` removal while still rejecting unbalanced `<ruby>/<rt>` tags and non-ruby token drift.
4. **Denormalize -> Backfill (`id_output/*.json` -> Engine script)**: convert any kept explanatory `<ruby>Teks<rt>Ruby</rt></ruby>` back to the engine's native syntax (automatically recalculating `N = len(Teks)` for Kirikiri `.scn`).
   ```bash
   $PFX -m copas_reverse.ruby denormalize "$WORK/id_output" --engine <engine> --out "$WORK/id_output_engine"
   ```

---

## Supported Engine Formats

| Engine | `--engine` | Native Engine Syntax | Universal VNTP Format | Special Notes |
|---|---|---|---|---|
| **AdvHD** | `advhd` | `{Teks:Ruby}` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Skips format specifiers like `{0:d}`, `{val:.2f}` |
| **Artemis `.ast`** | `artemis_ast` | `{"txruby",text="Ruby"}, "Teks", {"/ruby"}` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Structured Lua AST nodes: use `join_artemis_ast()` on extract and `split_artemis_ast()` when rebuilding `.ast` |
| **Artemis `.lua`** | `artemis_lua` | `[ruby text="Ruby"]Teks[/ruby]` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Quotes around `Ruby` may be double, single, or omitted on input |
| **BGI / Ethornell** (`BurikoCompiledScriptVer1.00`) | `bgi` | `<RRuby>Teks</R>` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Ruby sits immediately after `<R` with no space; reversed order normalized cleanly |
| **CatSystem2** | `catsystem2` | `[Teks/Ruby]` | `<ruby>Teks<rt>Ruby</rt></ruby>` | |
| **Circus** | `circus` | `｛Ruby／Teks｝` | `<ruby>Teks<rt>Ruby</rt></ruby>` | **Order is Ruby-first, Teks-second** (fullwidth `｛`/`／`/`｝`); automatically swapped both ways |
| **Kirikiri `.scn` (PSB)** | `kirikiri_scn` | `[Ruby, N]Teks` | `<ruby>Teks<rt>Ruby</rt></ruby>` | `N` = character count under ruby; `denormalize` **recomputes `N = len(Teks)`** automatically |
| **Kirikiri `.ks`** | `kirikiri_ks` | `[ruby text="Ruby"]Teks` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Never touches `[l]` or `[r]` line breaks; check for custom dev macros per game |
| **Kirikiri `.ks` (Hibiki Works macro)** | `hibiki` | `[Teks'Ruby]` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Example custom KAG ruby macro |
| **NeXAS** | `nexas` | `@rTeks@Ruby@` | `<ruby>Teks<rt>Ruby</rt></ruby>` | |
| **Ren'Py** | `renpy` | `{rb}Teks{/rb}{rt}Ruby{/rt}` | `<ruby>Teks<rt>Ruby</rt></ruby>` | |
| **LucaSystem** | `luca` | `$[Teks$/Ruby$]` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Key / VisualArt's decompiled scripts |
| **RPG Maker** | `rpgmaker` | `\r[Teks,Ruby]` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Also accepts `\rb[...]` and `\ruby[...]` on input |
| **Aozora / Narou / Yu-RIS / QLIE / Majiro** | `aozora` | `｜Teks《Ruby》` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Accepts `｜` or ASCII `|` |
| **SiglusEngine (`siglus-ssu`)** | `siglus_ssu` | `ruby("Ruby")Teksruby` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Decompiled inline form (e.g. `ruby("フォーチュンワールド")幸せな世界ruby`); note `siglus-ssu` / other Siglus toolchains vary per decompiler version |
| **SiglusEngine (multi-entry)** | *(script-level)* | Multi-entry split: `[1] prefix`, `[2] Ruby`, `[3] Teks`, `[4] suffix` (mis. lanjutan kalimat) | Combine into `<prefix><ruby>Teks<rt>Ruby</rt></ruby><suffix>` during extraction | When a Siglus extractor splits ruby across consecutive string-table indices, combine on extract and map back (or clear the ruby slot when phonetic furigana is stripped) on re-injection |
| **HTML / EPUB** | `html` | `<ruby>Teks<rt>Ruby</rt></ruby>` | `<ruby>Teks<rt>Ruby</rt></ruby>` | Normalizes optional `<rb>` / `<rp>` wrappers |
