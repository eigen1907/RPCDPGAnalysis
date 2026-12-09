#!/usr/bin/env python3
"""Collect completed geometry Condor shards into the RPCDumper output folders."""

import argparse
from collections import defaultdict
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory


PACKAGE = Path(__file__).resolve().parents[1]


def member(archive, name):
    header = archive.getmember(f"./{name}")
    if not header.isfile():
        raise ValueError(f"{name} is not a regular file in {archive.name}")
    return archive.extractfile(header)


def collect(run_dir, csv_dir, root_dir, recipe):
    jobs_path = run_dir / "inputs" / "jobs.tsv"
    jobs = [line.split() for line in jobs_path.read_text().splitlines() if line.strip()]
    if not jobs or any(len(job) != 5 for job in jobs):
        raise ValueError(f"Invalid job list {jobs_path}")
    for variant, _, _, seed, _ in jobs:
        if variant not in recipe["overlays"] or not seed.isdecimal():
            raise ValueError(f"Invalid geometry or seed: {variant}, {seed}")
    archive_dir = run_dir / "artifacts"
    archives = {archive_dir / f"{variant}-{seed}.tar.gz" for variant, _, _, seed, _ in jobs}
    if len(archives) != len(jobs):
        raise ValueError("Duplicate shard identities")
    missing = sorted(str(path.name) for path in archives if not path.is_file())
    if missing:
        raise FileNotFoundError(f"Waiting for {len(missing)} artifacts: {', '.join(missing)}")

    if csv_dir.exists() or root_dir.exists():
        raise FileExistsError("The campaign CSV or ROOT output already exists")

    grouped = defaultdict(list)
    with TemporaryDirectory(prefix="rpc-geometry-results-") as tmp:
        local_root = Path(tmp)
        for variant, workflow, events, seed, _ in jobs:
            with tarfile.open(archive_dir / f"{variant}-{seed}.tar.gz", "r:gz") as archive:
                metadata = json.load(member(archive, "job.json"))
                expected = (variant, workflow, int(events), int(seed))
                recorded = tuple(metadata[key] for key in ("variant", "workflow", "requested_events", "seed"))
                if recorded != expected:
                    raise ValueError(f"Job metadata mismatch for {variant} seed {seed}")
                geometry = member(archive, "geometry.csv").read()
                raw_hits = io.TextIOWrapper(member(archive, "rechits.csv"), encoding="utf-8", newline="")
                reader = csv.DictReader(raw_hits)
                fieldnames = reader.fieldnames
                hits = list(reader)
                if not fieldnames:
                    raise ValueError(f"Empty RecHit header for {variant} seed {seed}")
                dest = local_root / variant
                dest.mkdir(exist_ok=True)
                with member(archive, "rechits.root") as src, (dest / f"seed-{seed}.root").open("wb") as target:
                    shutil.copyfileobj(src, target)
                grouped[variant].append((metadata, geometry, fieldnames, hits))

        for variant, results in grouped.items():
            _, geometry, fields, _ = results[0]
            if any(item[1:3] != (geometry, fields) for item in results):
                raise ValueError(f"Geometry or RecHit schema differs among {variant} shards")

        shutil.copytree(local_root, root_dir)
        for variant, results in sorted(grouped.items()):
            _, geometry, fields, _ = results[0]
            dest = csv_dir / variant
            dest.mkdir(parents=True)
            (dest / "geometry.csv").write_bytes(geometry)
            with (dest / "rechits.csv").open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=["seed", *fields])
                writer.writeheader()
                for details, _, _, rows in results:
                    writer.writerows({"seed": details["seed"], **row} for row in rows)

            sample = {"jobs": [metadata for metadata, *_ in results]}
            for name in ("generated_events", "generated_muons"):
                counts = [job[name] for job in sample["jobs"]]
                sample[name] = sum(counts) if None not in counts else None
            (dest / "sample.json").write_text(json.dumps(sample, indent=2) + "\n")
            print(f"{variant}: {len(results)} shards, {sample['generated_muons']} generated muons")
    return tuple(grouped)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--output", type=Path, default=PACKAGE / "output")
    args = parser.parse_args()
    if not args.tag or Path(args.tag).name != args.tag or args.tag in (".", ".."):
        parser.error("Use a single campaign tag")
    run_dir = PACKAGE / "condor" / "logs" / args.tag
    csv_dir = args.output / "csv" / args.tag
    root_dir = args.output / "root" / args.tag
    recipe = json.loads((run_dir / "inputs" / "recipe.json").read_text())
    variants = collect(run_dir, csv_dir, root_dir, recipe)
    command = [
        sys.executable, str(PACKAGE / "scripts" / "rpc-plot-overlay.py"),
        "--csv-dir", str(csv_dir), "--plot-dir", str(args.output / "plots" / args.tag),
    ]
    for variant in variants:
        command += ["--variant", variant]
    command += recipe.get("plot_args", [])
    reference = run_dir / "inputs" / "reference.csv"
    if reference.is_file():
        command += ["--reference", str(reference)]
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
