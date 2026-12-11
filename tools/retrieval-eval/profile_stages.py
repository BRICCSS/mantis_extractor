"""M8b step 1: split a samply profile of ``retrieval-eval profile-loop`` into matching stages.

Record the profile in an administrator shell on Windows (samply needs the Windows Performance
Toolkit's xperf), then run this script, in any Python 3.11+, on the same machine:

    samply record --save-only -o profile.json.gz -- \
        tools/retrieval-eval/target/release/retrieval-eval.exe profile-loop --index <pointer> \
        --medmentions <corpus_pubtator.txt> --stopwords <stopwords.json> --threshold 0.7
    python tools/retrieval-eval/profile_stages.py profile.json.gz \
        tools/retrieval-eval/target/release/retrieval-eval.exe

samply may not find the executable's PDB (the executable names it by a relative path), so this
script resolves addresses itself with Windows' dbghelp.dll, inlined functions included. The
executable and its PDB must be the build that was recorded. Each sample goes to the innermost
stage named on its stack, and samples in retrieval are split the same way into its steps.

The tables name only functions of this project and the standard library, so they hold no text
(R12). Don't commit the profile itself.
"""

import argparse
import ctypes
import gzip
import json
import re
from collections import Counter
from ctypes import wintypes
from pathlib import Path
from typing import Any

STAGES = [
    ("tokenizer", r"tokens::impl\$0::tokenize|unicode_segmentation"),
    ("span generation and syntax rules", r"SpanRules::visit_spans"),
    (
        "query normalization",
        r"query_normalizer|normalize::fold|UnicodeNormalization|Decompositions|deunicode",
    ),
    ("building entries (`match_span` outside retrieval and rescoring)", r"extractor::match_span"),
    ("retrieval (`retrieve_ids`)", r"retrieve::retrieve_ids"),
    ("rescoring (`reported_similarity`)", r"Measure::reported_similarity"),
    ("selection (`resolve`)", r"extractor::resolve|keep_disjoint"),
]
RETRIEVAL = [
    ("query n-grams (`retrieval_grams`)", r"ngrams::retrieval_grams"),
    ("gram lookup (`GramTable::find`)", r"GramTable::find"),
    ("runs by size (`next_of_size`)", r"Runs::next_of_size|Runs::run"),
    ("copying the shortest lists (`append_to`)", r"U32s::append_to"),
    ("sorting the merged postings", r"slice::sort"),
    ("probing the longer lists (`retain_mut`, `seek`)", r"retain_mut|U32s::seek|U32s::has_at"),
    (
        "allocating and freeing",
        r"__rdl_|RawVecInner::(reserve|grow|try_allocate|deallocate)|finish_grow|^ntdll|^vcruntime",
    ),
]
BASE = 0x140000000


class SymbolInfo(ctypes.Structure):
    _fields_ = [
        ("size_of_struct", wintypes.ULONG),
        ("type_index", wintypes.ULONG),
        ("reserved", ctypes.c_uint64 * 2),
        ("index", wintypes.ULONG),
        ("size", wintypes.ULONG),
        ("mod_base", ctypes.c_uint64),
        ("flags", wintypes.ULONG),
        ("value", ctypes.c_uint64),
        ("address", ctypes.c_uint64),
        ("register", wintypes.ULONG),
        ("scope", wintypes.ULONG),
        ("tag", wintypes.ULONG),
        ("name_len", wintypes.ULONG),
        ("max_name_len", wintypes.ULONG),
        ("name", wintypes.WCHAR * 2000),
    ]


class LineInfo(ctypes.Structure):
    _fields_ = [
        ("size_of_struct", wintypes.DWORD),
        ("key", ctypes.c_void_p),
        ("line_number", wintypes.DWORD),
        ("file_name", ctypes.c_wchar_p),
        ("address", ctypes.c_uint64),
    ]


class Symbols:
    """Function names, innermost inline frame first, and the innermost line, for RVAs."""

    def __init__(self, exe: Path) -> None:
        self.dbg = ctypes.WinDLL("dbghelp.dll")
        self.process = wintypes.HANDLE(0x5EED)
        self.dbg.SymSetOptions(0x2 | 0x10)  # SYMOPT_UNDNAME | SYMOPT_LOAD_LINES
        self.dbg.SymInitializeW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
        if not self.dbg.SymInitializeW(self.process, str(exe.parent), False):
            raise OSError("SymInitializeW failed")
        load = self.dbg.SymLoadModuleExW
        load.restype = ctypes.c_uint64
        load.argtypes = [
            wintypes.HANDLE,
            wintypes.HANDLE,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            ctypes.c_uint64,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        if not load(self.process, None, str(exe), None, BASE, 0, None, 0):
            raise OSError("SymLoadModuleExW failed")
        self.dbg.SymFromAddrW.argtypes = [
            wintypes.HANDLE,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(SymbolInfo),
        ]
        self.dbg.SymAddrIncludeInlineTrace.restype = wintypes.DWORD
        self.dbg.SymAddrIncludeInlineTrace.argtypes = [wintypes.HANDLE, ctypes.c_uint64]
        self.dbg.SymQueryInlineTrace.argtypes = [
            wintypes.HANDLE,
            ctypes.c_uint64,
            wintypes.DWORD,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.dbg.SymFromInlineContextW.argtypes = [
            wintypes.HANDLE,
            ctypes.c_uint64,
            wintypes.ULONG,
            ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(SymbolInfo),
        ]
        self.cache: dict[int, list[str]] = {}

    @staticmethod
    def _info() -> SymbolInfo:
        info = SymbolInfo()
        info.size_of_struct = 88  # sizeof(SYMBOL_INFOW) without the name buffer
        info.max_name_len = 2000
        return info

    def line(self, rva: int) -> int:
        """Source line of the innermost (inline) frame at `rva`, or 0."""
        address = BASE + rva
        info = LineInfo()
        info.size_of_struct = ctypes.sizeof(LineInfo)
        displacement = wintypes.DWORD()
        context, index = wintypes.DWORD(), wintypes.DWORD()
        if self.dbg.SymAddrIncludeInlineTrace(
            self.process, address
        ) and self.dbg.SymQueryInlineTrace(
            self.process, address, 0, address, address, ctypes.byref(context), ctypes.byref(index)
        ):
            found = self.dbg.SymGetLineFromInlineContextW(
                self.process,
                ctypes.c_uint64(address),
                wintypes.ULONG(context.value),
                ctypes.c_uint64(0),
                ctypes.byref(displacement),
                ctypes.byref(info),
            )
        else:
            found = self.dbg.SymGetLineFromAddrW64(
                self.process,
                ctypes.c_uint64(address),
                ctypes.byref(displacement),
                ctypes.byref(info),
            )
        return info.line_number if found else 0

    def names(self, rva: int) -> list[str]:
        if rva in self.cache:
            return self.cache[rva]
        address = BASE + rva
        displacement = ctypes.c_uint64()
        info = self._info()
        found = self.dbg.SymFromAddrW(
            self.process, address, ctypes.byref(displacement), ctypes.byref(info)
        )
        names = []
        count = self.dbg.SymAddrIncludeInlineTrace(self.process, address)
        context, index = wintypes.DWORD(), wintypes.DWORD()
        if count and self.dbg.SymQueryInlineTrace(
            self.process, address, 0, address, address, ctypes.byref(context), ctypes.byref(index)
        ):
            for i in range(count):
                inline = self._info()
                if self.dbg.SymFromInlineContextW(
                    self.process,
                    address,
                    context.value + i,
                    ctypes.byref(displacement),
                    ctypes.byref(inline),
                ):
                    names.append(inline.name)
        names.append(info.name if found else "?")
        self.cache[rva] = names
        return names


def innermost(flat: list[str], patterns: list[tuple[str, str]], after: int) -> tuple[str, int]:
    best, at = "", after
    for label, pattern in patterns:
        for i in range(after + 1, len(flat)):
            if i > at and re.search(pattern, flat[i]):
                best, at = label, i
    return best, at


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("profile", type=Path)
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()

    with gzip.open(args.profile) as file:
        profile: dict[str, Any] = json.load(file)
    thread = max(profile["threads"], key=lambda t: t["samples"].get("length", 0))
    frames, funcs = thread["frameTable"], thread["funcTable"]
    resources, stacks = thread["resourceTable"], thread["stackTable"]
    symbols = Symbols(args.exe.resolve())

    def frame_names(frame: int) -> list[str]:
        resource = funcs["resource"][frames["func"][frame]]
        if resource is None or resource < 0:
            return ["?"]
        library = profile["libs"][resources["lib"][resource]]["name"]
        if library != args.exe.name:
            return [library]
        return list(reversed(symbols.names(frames["address"][frame])))  # outermost first

    lines: Counter[str] = Counter()
    stage: Counter[str] = Counter()
    retrieval: Counter[str] = Counter()
    total = 0
    for leaf, count in Counter(thread["samples"]["stack"]).items():
        chain: list[int] = []
        stack = leaf
        while stack is not None:
            chain.append(stacks["frame"][stack])
            stack = stacks["prefix"][stack]
        if not chain:
            continue
        flat = [name for frame in reversed(chain) for name in frame_names(frame)]
        total += count
        leaf_frame = chain[0]
        resource = funcs["resource"][frames["func"][leaf_frame]]
        if (
            resource is not None
            and resource >= 0
            and profile["libs"][resources["lib"][resource]]["name"] == args.exe.name
        ):
            rva = frames["address"][leaf_frame]
            if symbols.names(rva)[0].startswith("speed_metal_oxide::retrieve::retrieve_ids"):
                lines[f"retrieve.rs line {symbols.line(rva)}"] += count
        label, at = innermost(flat, STAGES, -1)
        stage[label or "other"] += count
        if label.startswith("retrieval"):
            step, _ = innermost(flat, RETRIEVAL, at)
            retrieval[step or "`retrieve_ids` itself (merge loop, counting, size loop)"] += count

    print(f"{total} samples at 1 kHz, main thread.\n")
    print("| stage | share |\n|---|---:|")
    for label, count in stage.most_common():
        print(f"| {label} | {100 * count / total:.1f}% |")
    inside = sum(retrieval.values())
    print("\n| inside retrieval | share of all | share of retrieval |\n|---|---:|---:|")
    for label, count in retrieval.most_common():
        print(f"| {label} | {100 * count / total:.1f}% | {100 * count / inside:.1f}% |")
    print("\nSamples whose innermost frame is `retrieve_ids` itself, by source line:\n")
    print("| line | share of all |\n|---|---:|")
    for label, count in lines.most_common(8):
        print(f"| {label} | {100 * count / total:.1f}% |")


if __name__ == "__main__":
    main()
