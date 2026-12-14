"""Universal ruby / furigana normalization for VNTP JSON hand-offs.

Canonical format inside VNTP JSON (`id_input` / `id_output`) and `.copas`:
    <ruby>Base<rt>Ruby</rt></ruby>

Why universal `<ruby>Base<rt>Ruby</rt></ruby>`:
- Unambiguous base-first, ruby-second order (avoids engine reversals like Circus
  `｛Ruby／Teks｝`, BGI `<RRuby>Teks</R>`, or Kirikiri `.scn` `[Ruby, N]Teks`).
- AI translators treat phonetic furigana as reading reference and omit `<ruby>`
  in output, while preserving explanatory/ateji ruby in `<ruby>Base<rt>Gloss</rt></ruby>`.
- On backfill, `denormalize` converts kept explanatory `<ruby>` tags back to each
  engine's native syntax (automatically recomputing character count `N` for
  Kirikiri `.scn`).

Usage:
    python -m copas_reverse.ruby normalize <in_json_or_dir> --engine <name> --out <out_path>
    python -m copas_reverse.ruby denormalize <in_json_or_dir> --engine <name> --out <out_path>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CANONICAL_RUBY_RE = re.compile(r"<ruby>([^<>\r\n]+)<rt>([^<>\r\n]+)</rt></ruby>", re.I)

SUPPORTED_ENGINES = (
    "advhd",
    "artemis_lua",
    "artemis_ast",
    "bgi",
    "catsystem2",
    "circus",
    "kirikiri_scn",
    "kirikiri_ks",
    "hibiki",
    "nexas",
    "renpy",
    "luca",
    "rpgmaker",
    "aozora",
    "siglus_ssu",
    "html",
)

# --- Engine -> canonical regexes ---
# AdvHD: {Teks:Ruby} — avoid Python format specifiers like {0:d} or {val:.2f}
_ADVHD_RE = re.compile(
    r"\{([^{}:\r\n]+):([^{}\r\n]*(?:[^\x00-\x7f]|[A-Za-z]{2,})[^{}\r\n]*)\}"
)
# Artemis .lua: [ruby text="Ruby"]Teks[/ruby]
_ARTEMIS_LUA_RE = re.compile(
    r'\[ruby\s+text=(?:"([^"\r\n]+)"|\'([^\'\r\n]+)\'|([^\]\s\r\n]+))\]([^\r\n]*?)\[/ruby\]',
    re.I,
)
# BGI / Ethornell (BurikoCompiledScriptVer1.00): <RRuby>Teks</R>
_BGI_RE = re.compile(r"<R([^<>\r\n]+)>([^<>\r\n]+)</R>")
# CatSystem2: [Teks/Ruby]
_CATSYSTEM2_RE = re.compile(r"\[([^\[\]/\r\n]+)/([^\[\]/\r\n]+)\]")
# Circus: ｛Ruby／Teks｝ (Ruby FIRST, Teks SECOND!)
_CIRCUS_RE = re.compile(r"｛([^｛｝／\r\n]+)／([^｛｝／\r\n]+)｝")
# Kirikiri .scn (PSB): [Ruby, N]Teks where N = number of base characters following ]
_KIRIKIRI_SCN_RE = re.compile(r"\[([^\[\],\r\n]+),\s*(\d+)\]")
# Kirikiri .ks: [ruby text="Ruby"]Teks[/ruby] OR single-char [ruby text="Ruby"]X
_KIRIKIRI_KS_CLOSED_RE = _ARTEMIS_LUA_RE
_KIRIKIRI_KS_SINGLE_RE = re.compile(
    r'\[ruby\s+text=(?:"([^"\r\n]+)"|\'([^\'\r\n]+)\'|([^\]\s\r\n]+))\]([^\[\r\n])',
    re.I,
)
# Kirikiri .ks custom macro (Hibiki Works): [Teks'Ruby]
_HIBIKI_RE = re.compile(r"\[([^\[\]'\r\n]+)'([^\[\]'\r\n]+)\]")
# NeXAS: @rTeks@Ruby@
_NEXAS_RE = re.compile(r"@r([^@\r\n]+)@([^@\r\n]+)@")
# Ren'Py: {rb}Teks{/rb}{rt}Ruby{/rt}
_RENPY_RE = re.compile(r"\{rb\}([^{}\r\n]+)\{/rb\}\{rt\}([^{}\r\n]+)\{/rt\}", re.I)
# LucaSystem: $[Teks$/Ruby$]
_LUCA_RE = re.compile(r"\$\[([^\]\r\n]+)\$/([^\]\r\n]+)\$\]")
# RPG Maker ruby plugins: \r[Teks,Ruby] / \rb[Teks,Ruby] / \ruby[Teks,Ruby]
_RPGMAKER_RE = re.compile(r"\\(?:ruby|rb|r)\[([^\]\r\n,]+),([^\]\r\n]+)\]", re.I)
# Aozora / Narou / Yu-RIS / QLIE / Majiro: ｜Teks《Ruby》 or |Teks《Ruby》
_AOZORA_RE = re.compile(r"[｜|]([^《》\r\n]+)《([^《》\r\n]+)》")
# SiglusEngine (siglus-ssu decompiler): ruby("Ruby")Teksruby
_SIGLUS_SSU_RE = re.compile(r'ruby\((?:"([^"\r\n]+)"|\'([^\'\r\n]+)\')\)([^\r\n]+?)ruby(?!\()')
# HTML / EPUB ruby with optional <rb>/<rp> wrappers
_HTML_RE = re.compile(
    r"<ruby>(?:<rb>)?([^<>\r\n]+?)(?:</rb>)?(?:<rp>[^<>\r\n]*</rp>)?<rt>([^<>\r\n]+)</rt>(?:<rp>[^<>\r\n]*</rp>)?</ruby>",
    re.I,
)


def _fmt_canonical(base: str, ruby: str) -> str:
    return f"<ruby>{base}<rt>{ruby}</rt></ruby>"


def _normalize_kirikiri_scn(text: str) -> str:
    out: list[str] = []
    pos = 0
    while pos < len(text):
        m = _KIRIKIRI_SCN_RE.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos:m.start()])
        ruby = m.group(1)
        count = int(m.group(2))
        base_start = m.end()
        base_end = base_start + count
        if count > 0 and base_end <= len(text):
            base = text[base_start:base_end]
            out.append(_fmt_canonical(base, ruby))
            pos = base_end
        else:
            out.append(m.group(0))
            pos = m.end()
    return "".join(out)


def normalize_text(text: str, engine: str) -> str:
    """Convert engine-native ruby markup in `text` to `<ruby>Base<rt>Ruby</rt></ruby>`."""
    eng = engine.strip().lower()
    if eng not in SUPPORTED_ENGINES:
        raise ValueError(f"unsupported engine {engine!r}; choose from {', '.join(SUPPORTED_ENGINES)}")
    if not text:
        return text
    if eng == "html" or eng == "artemis_ast":
        return _HTML_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "advhd":
        return _ADVHD_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "artemis_lua":
        return _ARTEMIS_LUA_RE.sub(lambda m: _fmt_canonical(m.group(4), m.group(1) or m.group(2) or m.group(3)), text)
    if eng == "bgi":
        return _BGI_RE.sub(lambda m: _fmt_canonical(m.group(2), m.group(1)), text)
    if eng == "catsystem2":
        return _CATSYSTEM2_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "circus":
        return _CIRCUS_RE.sub(lambda m: _fmt_canonical(m.group(2), m.group(1)), text)
    if eng == "kirikiri_scn":
        return _normalize_kirikiri_scn(text)
    if eng == "kirikiri_ks":
        res = _KIRIKIRI_KS_CLOSED_RE.sub(
            lambda m: _fmt_canonical(m.group(4), m.group(1) or m.group(2) or m.group(3)), text
        )
        return _KIRIKIRI_KS_SINGLE_RE.sub(
            lambda m: _fmt_canonical(m.group(4), m.group(1) or m.group(2) or m.group(3)), res
        )
    if eng == "hibiki":
        return _HIBIKI_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "nexas":
        return _NEXAS_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "renpy":
        return _RENPY_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "luca":
        return _LUCA_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "rpgmaker":
        return _RPGMAKER_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "aozora":
        return _AOZORA_RE.sub(lambda m: _fmt_canonical(m.group(1), m.group(2)), text)
    if eng == "siglus_ssu":
        return _SIGLUS_SSU_RE.sub(lambda m: _fmt_canonical(m.group(3), m.group(1) or m.group(2)), text)
    return text


def denormalize_text(text: str, engine: str) -> str:
    """Convert universal `<ruby>Base<rt>Ruby</rt></ruby>` back to engine-native ruby syntax."""
    eng = engine.strip().lower()
    if eng not in SUPPORTED_ENGINES:
        raise ValueError(f"unsupported engine {engine!r}; choose from {', '.join(SUPPORTED_ENGINES)}")
    if not text or "<ruby>" not in text.lower():
        return text
    if eng == "html":
        return text
    if eng == "artemis_ast":
        raise ValueError("artemis_ast uses structured Lua nodes; call split_artemis_ast(text) when rebuilding .ast")
    if eng == "advhd":
        return CANONICAL_RUBY_RE.sub(lambda m: f"{{{m.group(1)}:{m.group(2)}}}", text)
    if eng == "artemis_lua":
        return CANONICAL_RUBY_RE.sub(lambda m: f'[ruby text="{m.group(2)}"]{m.group(1)}[/ruby]', text)
    if eng == "bgi":
        return CANONICAL_RUBY_RE.sub(lambda m: f"<R{m.group(2)}>{m.group(1)}</R>", text)
    if eng == "catsystem2":
        return CANONICAL_RUBY_RE.sub(lambda m: f"[{m.group(1)}/{m.group(2)}]", text)
    if eng == "circus":
        return CANONICAL_RUBY_RE.sub(lambda m: f"｛{m.group(2)}／{m.group(1)}｝", text)
    if eng == "kirikiri_scn":
        return CANONICAL_RUBY_RE.sub(lambda m: f"[{m.group(2)}, {len(m.group(1))}]{m.group(1)}", text)
    if eng == "kirikiri_ks":
        return CANONICAL_RUBY_RE.sub(lambda m: f'[ruby text="{m.group(2)}"]{m.group(1)}', text)
    if eng == "hibiki":
        return CANONICAL_RUBY_RE.sub(lambda m: f"[{m.group(1)}'{m.group(2)}]", text)
    if eng == "nexas":
        return CANONICAL_RUBY_RE.sub(lambda m: f"@r{m.group(1)}@{m.group(2)}@", text)
    if eng == "renpy":
        return CANONICAL_RUBY_RE.sub(lambda m: f"{{rb}}{m.group(1)}{{/rb}}{{rt}}{m.group(2)}{{/rt}}", text)
    if eng == "luca":
        return CANONICAL_RUBY_RE.sub(lambda m: f"$[{m.group(1)}$/{m.group(2)}$]", text)
    if eng == "rpgmaker":
        return CANONICAL_RUBY_RE.sub(lambda m: f"\\r[{m.group(1)},{m.group(2)}]", text)
    if eng == "aozora":
        return CANONICAL_RUBY_RE.sub(lambda m: f"｜{m.group(1)}《{m.group(2)}》", text)
    if eng == "siglus_ssu":
        return CANONICAL_RUBY_RE.sub(lambda m: f'ruby("{m.group(2)}"){m.group(1)}ruby', text)
    return text


def split_artemis_ast(text: str) -> list[str | dict]:
    """Split canonical `<ruby>Base<rt>Ruby</rt></ruby>` into Artemis `.ast` node sequence.

    Example:
        'Halo <ruby>rival<rt>sahabat</rt></ruby>!'
        -> ['Halo ', {'tag': 'txruby', 'text': 'sahabat'}, 'rival', {'tag': '/ruby'}, '!']
    """
    nodes: list[str | dict] = []
    pos = 0
    for m in CANONICAL_RUBY_RE.finditer(text or ""):
        if m.start() > pos:
            nodes.append(text[pos:m.start()])
        nodes.append({"tag": "txruby", "text": m.group(2)})
        nodes.append(m.group(1))
        nodes.append({"tag": "/ruby"})
        pos = m.end()
    if pos < len(text or ""):
        nodes.append(text[pos:])
    return nodes


def join_artemis_ast(nodes: list) -> str:
    """Convert Artemis `.ast` ruby node sequence (`txruby` ... `/ruby`) into canonical `<ruby>` text."""
    out: list[str] = []
    i = 0
    while i < len(nodes):
        cur = nodes[i]
        if isinstance(cur, dict) and cur.get("tag") == "txruby" and i + 2 < len(nodes):
            base = nodes[i + 1]
            end = nodes[i + 2]
            if isinstance(base, str) and isinstance(end, dict) and end.get("tag") == "/ruby":
                out.append(_fmt_canonical(base, str(cur.get("text") or "")))
                i += 3
                continue
        if isinstance(cur, str):
            out.append(cur)
        i += 1
    return "".join(out)


def strip_all_ruby(text: str) -> str:
    """Remove all canonical `<ruby>Base<rt>Ruby</rt></ruby>`, keeping only `Base`."""
    return CANONICAL_RUBY_RE.sub(lambda m: m.group(1), text or "")


def convert_vntp_file(src_path: Path, dst_path: Path, engine: str, mode: str) -> tuple[int, int]:
    """Convert all `message` fields in one VNTP JSON file. Returns (total_entries, changed_entries)."""
    data = json.loads(src_path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError(f"{src_path}: top level must be a JSON array")
    fn = normalize_text if mode == "normalize" else denormalize_text
    changed = 0
    out_rows = []
    for row in data:
        if isinstance(row, dict) and isinstance(row.get("message"), str):
            new_msg = fn(row["message"], engine)
            if new_msg != row["message"]:
                changed += 1
                row = dict(row, message=new_msg)
        out_rows.append(row)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(json.dumps(out_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(out_rows), changed


def main(argv=None):
    ap = argparse.ArgumentParser(description="Normalize/denormalize VN engine ruby text in VNTP JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("normalize", "denormalize"):
        p = sub.add_parser(cmd, help=f"{cmd} ruby markup in VNTP JSON file or directory")
        p.add_argument("input", help="VNTP JSON file or directory")
        p.add_argument("--engine", required=True, choices=SUPPORTED_ENGINES)
        p.add_argument("--out", required=True, help="Output file (if input is file) or output directory")
    a = ap.parse_args(argv)
    inp = Path(a.input)
    out = Path(a.out)
    if inp.is_file():
        dst = out / inp.name if out.is_dir() else out
        total, changed = convert_vntp_file(inp, dst, a.engine, a.cmd)
        print(f"{a.cmd} ({a.engine}): {inp.name} -> {dst} ({changed}/{total} line(s) changed)")
        return 0
    files = sorted(f for f in inp.rglob("*.json") if f.is_file())
    if not files:
        print(f"no .json files found under {inp}", file=sys.stderr)
        return 1
    tot_files = tot_changed = 0
    for f in files:
        rel = f.relative_to(inp)
        _, ch = convert_vntp_file(f, out / rel, a.engine, a.cmd)
        tot_files += 1
        tot_changed += ch
    print(f"{a.cmd} ({a.engine}): {tot_files} file(s) -> {out} ({tot_changed} line(s) changed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
