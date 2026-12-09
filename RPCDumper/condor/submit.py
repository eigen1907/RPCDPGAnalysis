#!/usr/bin/env python3
"""Prepare or submit a Matrix campaign using a named geometry recipe."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory


PACKAGE = Path(__file__).resolve().parents[1]
RECIPES = PACKAGE / "condor" / "recipes"
LOGS = PACKAGE / "condor" / "logs"
DUMPER_FILES = (
    "plugins/BuildFile.xml",
    "plugins/RPCGeometryDumper.cc",
    "plugins/RPCRecHitDumper.cc",
    "test/RPCGeometryRecHitDumper_cfg.py",
    "scripts/rpc-export-rechits.py",
)


def relative_path(name):
    path = Path(name)
    if not path.parts or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Expected a relative recipe path: {name}")
    return path


def prepare_inputs(inputs, recipe_name, source):
    recipe_file = RECIPES / recipe_name / "recipe.json"
    recipe = json.loads(recipe_file.read_text())
    includes = recipe.get("required_includes", {})
    for master, required in includes.items():
        if (source / relative_path(master)).read_text().count(required) != 1:
            raise ValueError(f"{master} must include {required} exactly once")

    for variant in recipe["overlays"]:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", variant):
            raise ValueError(f"Invalid geometry variant {variant!r}")

    inputs.mkdir()
    shutil.copy2(recipe_file, inputs / "recipe.json")
    for name in ("job.sub", "worker.sh"):
        shutil.copy2(RECIPES / name, inputs / name)
    if recipe.get("reference"):
        shutil.copy2(PACKAGE / relative_path(recipe["reference"]), inputs / "reference.csv")

    with tarfile.open(inputs / "payload.tar.gz", "w:gz") as bundle:
        bundle.add(inputs / "recipe.json", arcname="recipe.json", recursive=False)
        for name in DUMPER_FILES:
            bundle.add(PACKAGE / name, arcname=f"RPCDumper/{name}", recursive=False)
        for variant, files in recipe["overlays"].items():
            for name in files:
                path = relative_path(name)
                bundle.add(source / path, arcname=f"cmssw/{variant}/{path.as_posix()}", recursive=False)
    return recipe


def prepare_campaign(run_dir, args, parser):
    if not args.recipe or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.recipe):
        parser.error("Use --recipe with a name under condor/recipes for a new campaign")
    jobs = 4 if args.jobs is None else args.jobs
    events = 100 if args.events is None else args.events
    seed = 812000 if args.seed_base is None else args.seed_base
    threads = 2 if args.threads is None else args.threads
    if min(jobs, events, seed, threads) < 1:
        parser.error("Job count, events, first seed and threads must be positive")

    LOGS.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".prepare-", dir=LOGS) as tmp:
        campaign = Path(tmp) / run_dir.name
        campaign.mkdir()
        inputs = campaign / "inputs"
        recipe = prepare_inputs(inputs, args.recipe, args.cmssw_src or PACKAGE.parents[1])
        sample = args.sample or recipe["default_sample"]
        if sample not in recipe["workflows"]:
            parser.error(f"Unknown sample {sample}. Choose {', '.join(recipe['workflows'])}")
        variants = recipe["overlays"]
        if not variants:
            parser.error("The recipe must define at least one geometry variant")
        if seed + len(variants) * jobs - 1 > 900000000:
            parser.error("The seed range exceeds the CMS random-number service range")
        workflow = recipe["workflows"][sample]
        for name in ("artifacts", "job_logs"):
            (campaign / name).mkdir()
        with (inputs / "jobs.tsv").open("w") as stream:
            for variant in variants:
                for _ in range(jobs):
                    stream.write(f"{variant} {workflow} {events} {seed} {threads}\n")
                    seed += 1
        campaign.rename(run_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="Campaign name")
    parser.add_argument("--recipe", help="Recipe directory name for a new campaign")
    parser.add_argument("--cmssw-src", type=Path, help="CMSSW src directory holding the listed XML files")
    parser.add_argument("--sample", help="Matrix sample key defined in the recipe")
    parser.add_argument("--jobs", type=int, help="Jobs per geometry (default: 4)")
    parser.add_argument("--events", type=int, help="Events per job (default: 100)")
    parser.add_argument("--seed-base", type=int, help="First independent generator seed (default: 812000)")
    parser.add_argument("--threads", type=int, help="Threads per job (default: 2)")
    parser.add_argument("--submit", action="store_true", help="Send jobs to Condor")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.tag):
        parser.error("Use letters, numbers, underscores or hyphens in the campaign tag")

    run_dir = LOGS / args.tag
    if run_dir.is_dir():
        if any(value is not None for name, value in vars(args).items() if name not in ("tag", "submit")):
            parser.error("Use a new tag to change the prepared campaign inputs")
        print(f"Using the frozen submission inputs from {run_dir / 'inputs'}", flush=True)
    else:
        prepare_campaign(run_dir, args, parser)

    inputs = run_dir / "inputs"
    parameters = [f"run_dir={run_dir}", f"tag={args.tag}", str(inputs / "job.sub")]
    print(f"Campaign directory {run_dir}", flush=True)
    if not args.submit:
        subprocess.run(["condor_submit", "-dry-run", str(inputs / "job.ads"), *parameters], check=True)
        return

    receipt = run_dir / "job_logs" / "submission.log"
    try:
        with receipt.open("x") as log:
            result = subprocess.run(["condor_submit", *parameters], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            log.write(result.stdout)
    except FileExistsError:
        parser.error(f"Submission already attempted for this tag. See {receipt}")
    print(result.stdout, end="")
    if result.returncode:
        receipt.replace(receipt.with_name("submission_failed.log"))
    result.check_returncode()


if __name__ == "__main__":
    main()
