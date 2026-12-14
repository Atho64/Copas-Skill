# SiglusEngine

**Evidence**: `SiglusEngine.exe`, `scene/` folder with `*.ss` packed scenario.

**Layout**: scenario `*.ss` (encrypted/compressed blocks; partially documented), string/module tables with game-specific keys.

**Extract**: `siglus-ssu` (Siglus scene decompiler/recompiler), community Siglus toolchains, and VNTextPatch-family extractors cover several builds; many commercial builds need per-game keys. If the specific build is unsupported — stop and report.

**Indonesian injection**: structure-aware rebuild via the same toolchain that extracted (e.g. `siglus-ssu` recompile); lengths are table-driven, so same-length patching is only a fallback. ASCII fine.

**Ruby / furigana**: representation depends on the decompiler — `siglus-ssu` often emits inline `ruby("Ruby")Teksruby` (supported directly via `copas_reverse.ruby normalize/denormalize --engine siglus_ssu`), while other extractors split ruby across consecutive string-table entries (`[1] prefix`, `[2] Ruby`, `[3] Teks`, `[4] suffix`). Normalize to universal `<ruby>Teks<rt>Ruby</rt></ruby>` before translation; see `../guides/ruby_normalization.md`.

**Tools**: `siglus-ssu`, Siglus community toolchains, VNTextPatch-family (check support per build).
