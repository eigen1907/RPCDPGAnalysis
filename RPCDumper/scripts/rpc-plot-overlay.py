#!/usr/bin/env python3
"""Overlay endcap geometry variants, reference corners and one hit or Digi sample."""

import argparse
from collections import defaultdict
import csv
from itertools import cycle
import math
from pathlib import Path
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
import mplhep as hep


GEOMETRY_COLORS = ("#7a8288", "#c92a2a", "#1b9e5a", "#d97706")
HIT_COLOR = "#2c7da0"
OUTPUT = Path(__file__).resolve().parents[1] / "output"


def parse_disk(text):
    match = re.fullmatch(r"RE([+-])([1-9][0-9]*)", text)
    if match is None:
        raise argparse.ArgumentTypeError("Use a signed disk name such as RE+3")
    return (1 if match[1] == "+" else -1), int(match[2])


def read_disks(path, selected_ring, selected_disks):
    disks = defaultdict(list)
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            disk = int(row["region"]), int(row["station"])
            if disk[0] not in (-1, 1) or (selected_disks and disk not in selected_disks):
                continue
            if selected_ring is None or int(row["ring"]) == selected_ring:
                disks[disk].append(row)
    return disks


def outlines(rolls, label):
    by_id = {}
    for roll in rolls:
        corners = [(float(roll[f"x{i}"]), float(roll[f"y{i}"])) for i in range(1, 5)]
        by_id[roll["rawId"]] = [*corners, corners[0]]
    if len(by_id) != len(rolls):
        raise ValueError(f"{label} has duplicated roll IDs")
    return by_id


def draw(path, disk_label, geometries, geometry_labels, reference, reference_label, hits,
         hits_label, limit, cms_label, com, legend_loc, legend_fontsize, hit_size, hit_alpha,
         hit_color):
    fig, ax = plt.subplots(figsize=(8, 8))
    legend = []

    def add_contours(segments, color, style, label, width, zorder=2):
        if segments:
            ax.add_collection(LineCollection(segments, colors=color, linewidths=width,
                                             linestyles=style, zorder=zorder))
            legend.append(Line2D([], [], color=color, lw=width, ls=style, label=label))

    shared = {}
    if len(geometries) > 1:
        first, *others = geometries.values()
        shared = {raw_id: points for raw_id, points in first.items()
                  if all(other.get(raw_id) == points for other in others)}
    add_contours(list(shared.values()), "#8595a0", "--", "Shared geometry", 0.8, zorder=2)
    for idx, ((variant, rolls), color) in enumerate(zip(geometries.items(), cycle(GEOMETRY_COLORS))):
        width = 1.6 if idx == 0 else 1.7
        add_contours([points for raw_id, points in rolls.items() if raw_id not in shared],
                     color, "--", geometry_labels.get(variant, f"{variant} geometry"),
                     width, zorder=3 + 0.1 * idx)
    add_contours(list(reference.values()), "#1f1f1f", "-", reference_label, 2.3, zorder=4)

    dense_hits = len(hits) > 200 or hit_alpha < 1 or hit_size <= 6
    ax.scatter(
        [float(hit["global_x"]) for hit in hits],
        [float(hit["global_y"]) for hit in hits],
        s=hit_size, alpha=hit_alpha, facecolors=hit_color,
        edgecolors="none" if dense_hits else "white",
        linewidths=0 if dense_hits else 0.6 * min(1, hit_size / 30),
        rasterized=dense_hits, zorder=1.5 if dense_hits else 5,
    )
    legend.append(Line2D([], [], ls="none", marker="o", color=hit_color, markersize=5,
                         label=hits_label))

    ax.set(
        xlabel="Global x [cm]", ylabel="Global y [cm]",
        xlim=(-limit, limit), ylim=(-limit, limit), aspect="equal",
    )
    ax.tick_params(labelsize=15)
    ax.xaxis.label.set_size(19)
    ax.yaxis.label.set_size(19)
    ax.grid(color="#d5dee4", linewidth=0.6, zorder=0)
    fig.subplots_adjust(left=0.13, right=0.96, bottom=0.12, top=0.89)
    hep.cms.label(llabel=cms_label, data=False, loc=0, com=com, fontsize=16, ax=ax)
    ax.text(0.025, 0.975, disk_label, transform=ax.transAxes, ha="left", va="top",
            fontsize=16, fontweight="bold")
    handles = ax.legend(handles=legend, loc=legend_loc, fontsize=legend_fontsize,
                        labelspacing=0.3, frameon=False)
    handles.get_texts()[-1].set_fontweight("bold")
    fig.savefig(path, dpi=200)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv-dir", type=Path, default=OUTPUT / "csv")
    parser.add_argument("--plot-dir", type=Path, default=OUTPUT / "plots")
    parser.add_argument("--variant", action="append", required=True, help="CSV subdirectory for a geometry variant")
    parser.add_argument("--variant-label", nargs=2, action="append", default=[], metavar=("VARIANT", "LABEL"),
                        help="Override a geometry variant's legend label")
    parser.add_argument("--hits-variant", action="append", help="Create plots only for these samples")
    parser.add_argument("--hits-file", default="rechits.csv", help="Coordinate CSV filename in each sample directory")
    parser.add_argument("--hits-label", nargs=2, action="append", default=[], metavar=("VARIANT", "LABEL"),
                        help="Override the marker legend label for a geometry variant")
    parser.add_argument("--disk", action="append", type=parse_disk,
                        help="Signed station such as RE+3 (default: common endcap disks)")
    parser.add_argument("--ring", type=int, help="Draw only this ring")
    parser.add_argument("--reference", type=Path, help="Optional reference geometry CSV")
    parser.add_argument("--reference-label", default="Reference geometry")
    parser.add_argument("--limit", type=float, help="Common absolute limit of both axes in cm")
    parser.add_argument("--legend-loc", default="upper right", help="Matplotlib legend location")
    parser.add_argument("--legend-fontsize", type=float, default=10, help="Legend font size in points")
    parser.add_argument("--hit-size", type=float, default=30, help="RecHit marker area in square points")
    parser.add_argument("--hit-alpha", type=float, default=1, help="RecHit marker opacity")
    parser.add_argument("--hit-color", default=HIT_COLOR, help="RecHit marker fill color")
    parser.add_argument("--cms-label", default="Simulation Work in Progress")
    parser.add_argument("--com", type=float, help="Center-of-mass energy displayed in TeV")
    args = parser.parse_args()

    variants = tuple(dict.fromkeys(args.variant))
    if any(Path(name).name != name or name in ("", ".", "..") for name in variants):
        parser.error("--variant expects a CSV subdirectory name")
    samples = tuple(dict.fromkeys(args.hits_variant or variants))
    if not set(samples) <= set(variants):
        parser.error("--hits-variant must refer to a --variant")
    geometry_labels = dict(args.variant_label)
    hits_labels = dict(args.hits_label)
    if not (geometry_labels.keys() | hits_labels.keys()) <= set(variants):
        parser.error("--variant-label and --hits-label must refer to a --variant")
    if args.limit is not None and (not math.isfinite(args.limit) or args.limit <= 0):
        parser.error("--limit must be a positive finite number")
    if not math.isfinite(args.hit_size) or args.hit_size <= 0:
        parser.error("--hit-size must be a positive finite number")
    if not 0 <= args.hit_alpha <= 1:
        parser.error("--hit-alpha must be between 0 and 1")

    hep.style.use(hep.style.CMS)
    disks = tuple(dict.fromkeys(args.disk or ()))
    rows = {variant: read_disks(args.csv_dir / variant / "geometry.csv", args.ring, disks)
            for variant in variants}
    if not disks:
        disks = sorted(set.intersection(*(set(by_disk) for by_disk in rows.values())))
    if not disks:
        parser.error("No common endcap disks in the selected geometry CSVs")
    measured = read_disks(args.reference, args.ring, disks) if args.reference else {}
    geometry = {}
    reference = {}
    for region, station in disks:
        disk = (region, station)
        name = f"RE{'+' if region > 0 else '-'}{station}"
        geometry[disk] = {variant: outlines(rows[variant][disk], f"{variant} {name}")
                          for variant in variants}
        if any(not rolls for rolls in geometry[disk].values()):
            raise ValueError(f"One or more variants have no rolls for {name}")
        reference[disk] = outlines(measured.get(disk, []), f"reference {name}")

    coordinates = [coordinate for disk in disks
                   for rolls in (*geometry[disk].values(), reference[disk])
                   for outline in rolls.values() for corner in outline for coordinate in corner]
    limit = args.limit or math.ceil(max(map(abs, coordinates)) * 1.34 / 10) * 10

    for sample in samples:
        hit_rows = read_disks(args.csv_dir / sample / args.hits_file, args.ring, disks)
        destination = args.plot_dir / sample
        destination.mkdir(parents=True, exist_ok=True)
        for region, station in disks:
            disk = (region, station)
            name = f"RE{'+' if region > 0 else '-'}{station}"
            hits = hit_rows[disk]
            if any(hit["rawId"] not in geometry[disk][sample] for hit in hits):
                raise ValueError(f"{sample} {name} has points with unmatched raw IDs")
            label = f"{name}/{args.ring}" if args.ring is not None else name
            hits_label = hits_labels.get(sample, f"{sample} RecHits ({len(hits)})")
            draw(destination / f"{name}.png", label, geometry[disk], geometry_labels, reference[disk],
                 args.reference_label, hits, hits_label, limit, args.cms_label, args.com,
                 args.legend_loc, args.legend_fontsize, args.hit_size, args.hit_alpha, args.hit_color)
            print(f"{sample} {label}  {len(hits)} points  {len(reference[disk])} reference rolls")


if __name__ == "__main__":
    main()
