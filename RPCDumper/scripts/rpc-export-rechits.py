import argparse
from collections import Counter
import csv

import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root_file")
    parser.add_argument("csv_file")
    parser.add_argument("--endcap", action="store_true", help="Select endcap RPCs")
    parser.add_argument("--station", action="append", type=int, help="Select one or more stations")
    args = parser.parse_args()
    ROOT.gROOT.SetBatch(True)
    source = ROOT.TFile.Open(args.root_file)
    if not source or source.IsZombie():
        raise RuntimeError(f"Could not open {args.root_file}")
    tree = source.Get("rpcRecHitDumper/rpcRecHitsTree")
    if not tree:
        raise RuntimeError(f"Missing RPCRecHit tree in {args.root_file}")

    branch_names = {b.GetName() for b in tree.GetListOfBranches()}
    fields = {
        "run": "run",
        "event": "event",
        "region": "region",
        "station": "station",
        "ring": "ring",
        "rawId": "rawId",
        "global_x": "rechit_global_x",
        "global_y": "rechit_global_y",
        "global_z": "rechit_global_z",
        "local_x": "rechit_local_x",
        "local_y": "rechit_local_y",
        "first_strip": "rechit_first_strip",
        "cluster_size": "rechit_cls",
    }
    if not set(fields.values()) <= branch_names:
        raise RuntimeError(f"Missing branches: {set(fields.values()) - branch_names}")
    counts = Counter()
    with open(args.csv_file, "w", newline="") as out:
        writer = csv.DictWriter(out, ["entry", *fields])
        writer.writeheader()
        for index, row in enumerate(tree):
            if args.endcap and row.region == 0:
                continue
            if args.station and row.station not in args.station:
                continue
            writer.writerow({"entry": index, **{column: getattr(row, branch) for column, branch in fields.items()}})
            counts[(int(row.region), int(row.station))] += 1
    print(f"{tree.GetEntries()} total RPC RecHits. exported counts by region and station: {sorted(counts.items())}")


if __name__ == "__main__":
    main()
