"""Convert the raw ds004604 BIDS metadata to Turtle with PyNIDM 5."""

import argparse
from pathlib import Path

from rdflib import Graph

from study_nidm_workflow import ROOT, WORK_DIR, participant_ids, run_tool, staged_output, t1w_name, t1w_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bids-root", type=Path, default=ROOT, help="BIDS dataset with the T1 images present")
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR, help="Directory for intermediate Turtle files")
    args = parser.parse_args()
    bids_root = args.bids_root.resolve()
    destination = args.work_dir.resolve() / "bids_nidm.ttl"
    try:
        ids = participant_ids(bids_root)
        missing = []
        for subject in ids:
            scan = bids_root / subject / "anat" / t1w_name(subject)
            if not scan.is_file():
                missing.append(scan.name)
                continue
            with scan.open("rb") as file:
                if file.read(3) != b"\x1f\x8b\x08":
                    missing.append(scan.name)
        if missing:
            raise ValueError(
                f"{len(missing)} T1 images are missing or are not gzip images (first: {missing[0]}). "
                "Use a BIDS checkout with the Git-annex content present, or point --bids-root at it."
            )
        with staged_output(destination) as staged:
            run_tool("pynidm", "bids2nidm", "-d", bids_root, "-no_concepts", "-o", staged)
            t1w_sources(Graph().parse(staged), ids)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {destination} for {len(ids)} participants.")


if __name__ == "__main__":
    main()
