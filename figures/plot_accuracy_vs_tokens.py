"""Rebuild the 25-point accuracy-versus-tokens figure; Python 3, no dependencies."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

LANGUAGES = {
    "eng": ("English", "#182F55"),
    "spa": ("Spanish", "#315886"),
    "amh": ("Amharic", "#087873"),
    "yor": ("Yoruba", "#764594"),
    "zul": ("Zulu", "#AD4A27"),
}
EFFORTS = ("off", "low", "medium", "high", "max")


def summarize(path):
    groups = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            group = row["lang"], row["effort"]
            item = int(row["problem_id"])
            if item in groups[group]:
                raise ValueError(f"Duplicate record: {group}, item {item}")
            groups[group][item] = int(row["output_tokens"]), int(row["correct"])
    expected = {(language, effort) for language in LANGUAGES for effort in EFFORTS}
    if groups.keys() != expected or any(rows.keys() != set(range(250)) for rows in groups.values()):
        raise ValueError("Expected each language and effort to contain problem IDs 0–249")
    return {
        group: (median(t for t, _ in rows.values()), 100 * sum(k for _, k in rows.values()) / len(rows))
        for group, rows in groups.items()
    }


def build_svg(values):
    def x(tokens):
        return round(125 + tokens * 0.505, 1)

    def y(pct):
        return round(514 - (pct - 65) * 9.8, 1)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675" role="img" aria-labelledby="title description">',
        '<title id="title">Math accuracy versus median output tokens</title>',
        '<desc id="description">Percent correct versus median total output tokens for five languages, with 250 problems per point. Each line connects off, low, medium, high, and max in order.</desc>',
        '<rect width="1200" height="675" fill="#FCFBF8"/>',
        '<g font-family="Segoe UI, Arial, sans-serif" fill="#172945">',
        '<text x="72" y="72" font-size="41" font-weight="700">Math accuracy vs. output tokens</text>',
        '<text x="75" y="112" font-size="22" fill="#475a72">Five effort settings per language, from off to max</text>',
        '<text x="125" y="151" font-size="18" font-weight="600">Accuracy</text>',
    ]
    for pct in range(65, 101, 5):
        parts.append(f'<path d="M125 {y(pct):g} H1034" stroke="#D6DEE8"/><text x="110" y="{y(pct)+6:g}" text-anchor="end" font-size="18">{pct}%</text>')
    for ticks in range(0, 1801, 300):
        parts.append(f'<path d="M{x(ticks):g} 514 v7" stroke="#64748b"/><text x="{x(ticks):g}" y="548" text-anchor="middle" font-size="18">{ticks:,}</text>')
    parts.extend([
        '<path d="M125 171 V514 H1034" stroke="#64748b" fill="none"/>',
        '<text x="580" y="583" font-size="21" font-weight="600" text-anchor="middle">Median total output tokens</text>',
        '<circle cx="805" cy="132" r="6" fill="#FCFBF8" stroke="#172945" stroke-width="2"/><text x="818" y="138" font-size="17">Off</text>',
        '<circle cx="875" cy="132" r="3.5" fill="#172945"/><text x="887" y="138" font-size="17">Low to high</text>',
        '<rect x="1004" y="126" width="12" height="12" fill="#172945" rx="1"/><text x="1025" y="138" font-size="17">Max</text>',
    ])
    for lang, (name, color) in LANGUAGES.items():
        points = " ".join(f"{x(t):g},{y(a):g}" for e in EFFORTS for t, a in [values[lang, e]])
        parts.append(f'<g aria-label="{name}"><polyline points="{points}" fill="none" stroke="{color}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>')
        for effort in EFFORTS:
            t, a = values[lang, effort]
            xx, yy = x(t), y(a)
            data = f'data-lang="{lang}" data-effort="{effort}" data-median="{t:g}" data-accuracy="{a:g}"'
            label = f'<title>{name}, {effort}: {a:g}% correct at {t:g} median output tokens</title>'
            if effort == "max":
                parts.append(f'<rect x="{xx-5.5:g}" y="{yy-5.5:g}" width="11" height="11" rx="1" fill="{color}" {data}>{label}</rect>')
                offset = -7 if lang == "eng" else 5 if lang == "spa" else 6
                parts.append(f'<text x="{xx+13:g}" y="{yy+offset:g}" font-size="20" font-weight="700" fill="{color}" paint-order="stroke" stroke="#FCFBF8" stroke-width="4" stroke-linejoin="round">{name}</text>')
            else:
                r, fill, stroke, w = (5.3, "#FCFBF8", color, 2) if effort == "off" else (4, color, "#FCFBF8", 1)
                parts.append(f'<circle cx="{xx:g}" cy="{yy:g}" r="{r:g}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" {data}>{label}</circle>')
        parts.append("</g>")
    parts.extend([
        '<text x="75" y="621" font-size="16" fill="#475a72">250 problems per point. Total output tokens include any hidden thinking.</text>',
        '<text x="75" y="648" font-size="16" fill="#475a72">Source: results.csv. Max includes selected higher-cap reruns.</text>',
        "</g></svg>",
    ])
    return "\n".join(parts) + "\n"


def main():
    directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=directory.parent / "results.csv")
    parser.add_argument("--output", type=Path, default=directory / "accuracy-vs-median-output-tokens.svg")
    args = parser.parse_args()
    args.output.write_bytes(build_svg(summarize(args.results)).encode("utf-8"))


if __name__ == "__main__":
    main()
