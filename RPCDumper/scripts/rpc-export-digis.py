#!/usr/bin/env python3
"""Export standard RPCDigi coordinates from the RPCDigiDumper ROOT tree."""

import argparse
import csv

import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root_file")
    parser.add_argument("csv_file")
    parser.add_argument("--endcap", action="store_true", help="Select endcap RPCs")
    parser.add_argument("--station", type=int, action="append", help="Select one or more stations")
    args = parser.parse_args()
    fields = ("run", "lumi", "event", "region", "station", "ring", "rawId", "strip", "bx",
              "has_y", "coordinate_y", "local_x", "local_y", "global_x", "global_y", "global_z")

    with ROOT.TFile.Open(args.root_file) as source:
        if not source or source.IsZombie():
            raise ValueError(f"Cannot open {args.root_file}")
        tree = source.Get("rpcDigiDumper/simMuonRPCDigisTree")
        if not tree:
            raise ValueError(f"Standard RPC Digi dump is missing from {args.root_file}")
        with open(args.csv_file, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for digi in tree:
                if args.endcap and digi.region == 0:
                    continue
                if args.station and digi.station not in args.station:
                    continue
                writer.writerow({field: int(digi.has_y) if field == "has_y" else getattr(digi, field)
                                 for field in fields})


if __name__ == "__main__":
    main()
