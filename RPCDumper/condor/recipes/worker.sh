#!/usr/bin/env bash
set -eo pipefail

if (( $# < 5 || $# > 6 )); then
    echo "Usage: $0 variant workflow events seed threads [existing-step3.root]" >&2
    exit 2
fi
variant=$1
workflow=$2
events=$3
seed=$4
threads=$5
submission_dir=$PWD

for number in "$events" "$seed" "$threads"; do
    if ! [[ "$number" =~ ^[1-9][0-9]*$ ]]; then
        echo "Expected a positive integer, received $number" >&2
        exit 2
    fi
done

work=$(mktemp -d "${_CONDOR_SCRATCH_DIR:-/tmp}/rpc-geometry.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/payload" "$work/results" "$work/matrix"
tar -xf "$submission_dir/payload.tar.gz" -C "$work/payload"
out="$work/results"
bundle="$work/payload"
settings=$(python3 - "$bundle/recipe.json" "$variant" "$workflow" <<'PYTHON'
import json
import sys

with open(sys.argv[1]) as source:
    recipe = json.load(source)
variant, workflow = sys.argv[2:]
if variant not in recipe["overlays"] or workflow not in recipe["workflows"].values():
    raise SystemExit(f"Unknown recipe variant or workflow: {variant}, {workflow}")
print(recipe["release"])
print(recipe["scram_arch"])
print(recipe["geometry_module"])
for argument in recipe.get("export_args", []):
    print(argument)
PYTHON
)
mapfile -t settings <<< "$settings"
recipe_release=${settings[0]}
export SCRAM_ARCH="${settings[1]}"
geometry_module=${settings[2]}
export_args=("${settings[@]:3}")
reco_file=""
gen_file=""
if (( $# == 6 )); then
    reco_file=$(realpath -e -- "$6")
    possible_gen="$(dirname -- "$reco_file")/step1.root"
    if test -f "$possible_gen"; then gen_file=$possible_gen; fi
fi

source /cvmfs/cms.cern.ch/cmsset_default.sh
cd "$work"
scram project CMSSW "$recipe_release"
cd "$recipe_release/src"
mkdir RPCDPGAnalysis
cp -a -- "$bundle/RPCDumper" RPCDPGAnalysis/
if test -d "$bundle/cmssw/$variant"; then
    cp -a -- "$bundle/cmssw/$variant/." .
fi
eval "$(scram runtime -sh)"
if ! scram b -j "$threads" > "$out/build.log" 2>&1; then
    tail -60 "$out/build.log" >&2
    exit 1
fi

if test -z "$reco_file"; then
    cd "$work/matrix"
    customization="--customise_commands \"process.RandomNumberGeneratorService.generator.initialSeed=cms.untracked.uint32($seed)\""
    if ! runTheMatrix.py --what upgrade -l "$workflow" --maxSteps 3 --nEvents "$events" \
            --keep 1,2,3 -j 1 -t "$threads" --apply 0 --command "$customization" > "$out/matrix.log" 2>&1 ||
            ! grep -Fq 'Step0-PASSED Step1-PASSED Step2-PASSED' "$out/matrix.log"; then
        tail -60 "$out/matrix.log" >&2
        for log in "$work/matrix"/"$workflow"_*/step*.log; do
            if test -f "$log"; then tail -25 "$log" >&2; fi
        done
        exit 1
    fi
    roots=("$work/matrix"/"$workflow"_*/step3.root)
    if (( ${#roots[@]} != 1 )) || ! test -s "${roots[0]}"; then
        echo "Expected one nonempty step3.root" >&2
        exit 1
    fi
    reco_file=${roots[0]}
    gen_file="$(dirname -- "$reco_file")/step1.root"
fi

cd "$out"
cfg="$CMSSW_BASE/src/RPCDPGAnalysis/RPCDumper/test/RPCGeometryRecHitDumper_cfg.py"
if ! cmsRun "$cfg" geometry="$geometry_module" geometryFile=geometry.csv > geometry.log 2>&1; then
    tail -50 geometry.log >&2
    exit 1
fi
if ! cmsRun "$cfg" geometry="$geometry_module" inputFiles="file:$reco_file" outputFile=rechits.root > rechits.log 2>&1; then
    tail -50 rechits.log >&2
    exit 1
fi
python3 "$CMSSW_BASE/src/RPCDPGAnalysis/RPCDumper/scripts/rpc-export-rechits.py" rechits.root rechits.csv "${export_args[@]}"

python3 - "$variant" "$workflow" "$seed" "$events" "$gen_file" <<'PY'
import json
import sys

variant, workflow, seed, requested_events, gen_file = sys.argv[1:]
metadata = dict(variant=variant, workflow=workflow, seed=int(seed),
                requested_events=int(requested_events), generated_muons=None, generated_events=None)
if gen_file:
    from DataFormats.FWLite import Events, Handle

    events = Events(gen_file)
    particles = Handle("std::vector<reco::io_v1::GenParticle>")
    muons = 0
    n_events = 0
    for event in events:
        event.getByLabel("genParticles", particles)
        muons += sum(abs(p.pdgId()) == 13 and p.status() == 1 for p in particles.product())
        n_events += 1
    metadata.update(generated_muons=muons, generated_events=n_events)
with open("job.json", "w") as output:
    json.dump(metadata, output, indent=2)
PY

tar -czf "$submission_dir/results.tar.gz" -C "$out" .
