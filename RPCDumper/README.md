# RPCDumper

Simple tools to validate RPC Digi, RecHit, and Geometry outputs in CMSSW.

## D128 geometry and standard RPC RecHits

The D128 study uses `CMSSW_20_1_0_pre6`, `el9_amd64_gcc14`, and the stock Phase-2
`rpcRecHits` producer. The v6 jobs use the release XML. The v7 jobs use the local
D128 master XML and its `rpcf/2030/v7/rpcf.xml`. The job wrapper builds the geometry
and RecHit dumpers in scratch.

The v7 sensitive trapezoids use the dimensions and station-level radial centers
from Ivan's July 2024 readout-plane coordinates. The aluminum and Bakelite
dimensions are estimated from the clearances in the v6 model. The Geant4
overlap check covers both endcaps of ME3 and ME4.

### SingleMu results and plots

- `output/csv/rpcf_2030_v{6,7}/` holds roll corners and RE±3/4 RecHits.
- `output/csv/reference/ivan_20240722.csv` holds the 24 documented iRPC readout outlines.
- `output/root/rpcf_2030_v{6,7}` links to the SingleMu ROOT files on EOS.
- `output/configs/CMSSW_20_1_0_pre6/38407.911_SingleMuPt10+Run4D128_DD4hep/`
  holds the shared Matrix Python configs and step descriptions. Its `runs/`
  subdirectories hold each geometry's XML snapshots, logs, and ROOT links.
- `output/plots/rpcf_2030_v{6,7}/` holds one CMS plot per disk, with both iRPC
  geometries, the Ivan reference and the RecHits corresponding to the folder.

Run from `RPCDumper` in a Python environment with `mplhep` and Matplotlib.
The plots were tested with `mplhep==0.3.59` and `matplotlib==3.8.4`.

```bash
python3 scripts/rpc-plot-overlay.py \
  --variant rpcf_2030_v6 --variant rpcf_2030_v7 --ring 1 --limit 350 \
  --legend-loc center --legend-fontsize 12 \
  --disk RE+3 --disk RE-3 --disk RE+4 --disk RE-4 \
  --variant-label rpcf_2030_v6 "Readout panel with v6" --variant-label rpcf_2030_v7 "Readout panel with v7" \
  --reference output/csv/reference/ivan_20240722.csv --reference-label "Readout panel (Reference)" \
  --hits-label rpcf_2030_v6 "iRPC RecHits with v6" --hits-label rpcf_2030_v7 "iRPC RecHits with v7" \
  --cms-label "Phase2 Simulation Work in Progress" --com 14.0
```

Use `--csv-dir` and `--plot-dir` for another dataset, repeat `--disk` to select
stations, and use `--hits-variant` to select which RecHit samples get a plot.
Without `--disk`, the script draws the endcap disks present in every variant.

### TenMu batch runs

- `condor/recipes/job.sub` and `worker.sh` provide the shared submission and
  execution steps.
- `condor/recipes/d128/recipe.json` selects the release, geometry loader, Matrix
  workflows, XML overlays, and export and plot options for this study.
- `condor/logs/<tag>/inputs/` holds the campaign's frozen recipe, submit file,
  worker, job list, payload, reference CSV, and dry-run ads.
- `condor/logs/<tag>/job_logs/` holds submission and job logs.
- `condor/logs/<tag>/artifacts/` holds the archives returned by the workers.

The D128 recipe defaults to TenMu Matrix `38421.911`. The submit command
defaults to four jobs per geometry and 100 events per job, with an independent
generator seed for each job.

```bash
python3 condor/submit.py tenmu-001 --recipe d128
python3 condor/submit.py tenmu-001 --submit
python3 condor/collect.py tenmu-001
```

The first command prepares and validates the inputs. For a prepared tag such as
`d128-tenmu`, use its tag with `--submit`. For a new campaign, use `--sample`,
`--jobs`, `--events`, `--seed-base`, or `--threads` on the preparation command
to set the job parameters. Use `--cmssw-src` to read the recipe's XML overlay
paths from another CMSSW checkout.

Collect after all shards complete. The collector writes geometry and RecHit
CSVs, RecHit ROOT files, and plots under the campaign tag in the corresponding
`output/` folders. Each variant's `sample.json` records the generated-muon
count for normalizing hit maps.

## Setup

```bash
export SCRAM_ARCH=el9_amd64_gcc14
cmsrel CMSSW_16_1_0_pre4
cd CMSSW_16_1_0_pre4/src
cmsenv

git cms-init
git cms-merge-topic eigen1907:rpc-rechit_from-${CMSSW_VERSION}
git clone https://github.com/eigen1907/RPCDPGAnalysis.git

scram b -j8
mkdir ../relval
cd ../relval
```

## Workflow Check

```bash
runTheMatrix.py --what upgrade -n | grep rpcDevel
runTheMatrix.py --what upgrade -l 36034.62
```

## Simple Muon Gun Test

```bash
cmsDriver.py SingleMuFlatPt2To100_cfi -s GEN,SIM -n 10000 --conditions auto:phase2_realistic_T35 --beamspot DBrealisticHLLHC --datatier GEN-SIM --eventcontent FEVTDEBUG --geometry ExtendedRun4D125 --era Phase2C22I13M9 --fileout file:step1.root --nThreads 16 > step1.log 2>&1

cmsDriver.py step2 -s DIGI:pdigi_valid,L1TrackTrigger,L1,L1P2GT,DIGI2RAW,HLT:@relvalRun4 --conditions auto:phase2_realistic_T35 --datatier GEN-SIM-DIGI-RAW -n -1 --eventcontent FEVTDEBUGHLT --geometry ExtendedRun4D125 --era Phase2C22I13M9,phase2_rpc_devel --filein file:step1.root --fileout file:step2.root --nThreads 16 > step2.log 2>&1

cmsDriver.py step3 -s RAW2DIGI,RECO,RECOSIM,PAT --conditions auto:phase2_realistic_T35 --datatier GEN-SIM-RECO -n -1 --eventcontent FEVTDEBUGHLT --geometry ExtendedRun4D125 --era Phase2C22I13M9,phase2_rpc_devel --filein file:step2.root --fileout file:step3.root --nThreads 16 > step3.log 2>&1
```

## Dumpers

```bash
cmsRun ${CMSSW_BASE}/src/RPCDPGAnalysis/RPCDumper/test/RPCDigiDumper_cfg.py geometry=Configuration.Geometry.GeometryDD4hepExtendedRun4D128Reco_cff inputFiles=file:step2.root outputFile=digis.root > RPCDigiDumper.log 2>&1
cmsRun ${CMSSW_BASE}/src/RPCDPGAnalysis/RPCDumper/test/RPCRecHitDumper_cfg.py inputFiles=file:step3.root outputFile=rechits.root > RPCRecHitDumper.log 2>&1
cmsRun ${CMSSW_BASE}/src/RPCDPGAnalysis/RPCDumper/test/RPCGeometryDumper_cfg.py > RPCGeometryDumper.log 2>&1
```

For a Digi geometry overlay, export the standard Digi tree with
`python3 scripts/rpc-export-digis.py digis.root digis.csv --endcap --station 3 --station 4`.
Run `rpc-plot-overlay.py` with `--hits-file digis.csv` and the Digi legend labels.

## Print and Plot

```bash
rpc-print-digi.py -i digis.root > digis.txt
rpc-print-rechit.py -i rechits.root > rechits.txt

rpc-plot-geo.py -g geometry.csv -o ./plots/geometry
rpc-plot-digi.py -i digis.root -g geometry.csv -o ./plots/digis
rpc-plot-rechit.py -i rechits.root -g geometry.csv -o ./plots/rechits
```

## Outputs

- digis.root: dumped Digi objects
- rechits.root: dumped RecHit objects
- geometry.csv: dumped RPC geometry
- digis.txt, rechits.txt: simple text summaries
- plots/: quick debug plots
