"""Join the BIDS and linked FreeSurfer graphs into study_nidm.ttl."""

import argparse
from pathlib import Path

from rdflib import Graph

from study_nidm_workflow import ROOT, WORK_DIR, check_freesurfer_links, participant_ids, run_tool, staged_output, t1w_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR, help="Directory for intermediate Turtle files")
    parser.add_argument("--output", type=Path, default=ROOT / "study_nidm.ttl")
    args = parser.parse_args()
    work_dir = args.work_dir.resolve()
    destination = args.output.resolve()
    bids_file = work_dir / "bids_nidm.ttl"
    fs_file = work_dir / "freesurfer_nidm.ttl"
    try:
        inputs = (bids_file, fs_file)
        if destination in (*inputs, ROOT / "nidm.ttl"):
            raise ValueError("Choose an output path distinct from the intermediate files and the legacy nidm.ttl.")
        if not all(path.is_file() for path in inputs):
            raise ValueError(f"Run steps 1 and 2 first. Expected {bids_file} and {fs_file}.")
        if any("," in str(path) for path in inputs):
            raise ValueError("The work directory cannot contain a comma when using pynidm concat.")
        with staged_output(destination) as staged:
            run_tool("pynidm", "concat", "-nl", ",".join(map(str, inputs)), "-o", staged)
            study = Graph().parse(staged)
            ids = participant_ids(ROOT)
            activities = check_freesurfer_links(study, t1w_sources(study, ids))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {destination} with {activities} linked FreeSurfer activities for {len(ids)} participants.")


if __name__ == "__main__":
    main()
