"""Annotate the existing FreeSurfer stats and retain their links to the BIDS graph."""

import argparse
from pathlib import Path

from rdflib import BNode, Graph, RDF
from segstats_jsonld.fs_to_nidm import add_seg_data, read_buildstamp
from segstats_jsonld.fsutils import create_cde_graph, convert_stats_to_nidm, read_stats

from study_nidm_workflow import (
    NDAR, NFO, NIDM, PROV, ROOT, WORK_DIR, check_freesurfer_links,
    participant_ids, staged_output, t1w_name, t1w_sources,
)

# recon-all stats supported by segstats_jsonld's subject-directory converter.
STATS_FILES = ("aseg.stats", "brainvol.stats", "wmparc.stats", "entowm.stats", "vsinus.stats") + tuple(
    f"{hemi}.{atlas}.stats"
    for hemi in ("lh", "rh")
    for atlas in ("aparc", "aparc.a2009s", "aparc.DKTatlas", "aparc.pial", "BA_exvivo", "BA_exvivo.thresh", "w-g.pct")
)


def annotate(subject_dir, source):
    subject = subject_dir.name
    # Provide the same subject, T1 acquisition, and project identifiers that
    # segstats2nidm uses with -n, with only this participant in the context.
    association = BNode()
    seed = [
        (source.project, RDF.type, NIDM.Project),
        (source.subject, NDAR.src_subject_id, source.subject_id),
        (source.acquisition, PROV.qualifiedAssociation, association),
        (association, PROV.agent, source.subject),
        (source.scan, RDF.type, NIDM.AcquisitionObject),
        (source.scan, NIDM.hadAcquisitionModality, NIDM.MagneticResonanceImaging),
        (source.scan, NIDM.hadImageUsageType, NIDM.Anatomical),
        (source.scan, PROV.wasGeneratedBy, source.acquisition),
        (source.scan, NFO.filename, source.filename),
    ]
    graph = Graph()
    for triple in seed:
        graph.add(triple)

    version = read_buildstamp(subject_dir)
    for name in STATS_FILES:
        stats_file = subject_dir / "stats" / name
        if not stats_file.is_file():
            continue
        measures, header = read_stats(str(stats_file))
        entity, document = convert_stats_to_nidm(measures)
        graph.parse(data=document.serialize(format="rdf", rdf_format="turtle"), format="turtle")
        add_seg_data(
            nidmdoc=graph, header=header, subjid=subject, fs_stats_entity_id=entity.identifier,
            add_to_nidm=True, acq_filename=[t1w_name(subject)], freesurfer_version=version,
        )

    check_freesurfer_links(graph, {subject: source})
    for triple in seed:
        graph.remove(triple)
    return graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freesurfer-root", type=Path, default=ROOT / "derivatives" / "freesurfer")
    parser.add_argument("--work-dir", type=Path, default=WORK_DIR, help="Directory for intermediate Turtle files")
    args = parser.parse_args()
    work_dir = args.work_dir.resolve()
    fs_root = args.freesurfer_root.resolve()
    destination = work_dir / "freesurfer_nidm.ttl"
    try:
        ids = participant_ids(ROOT)
        missing = [
            f"{subject}/{name}"
            for subject in ids
            for name in ("aseg.stats", "lh.aparc.stats", "rh.aparc.stats")
            if not (fs_root / subject / "stats" / name).is_file()
        ]
        if missing:
            raise ValueError(f"Missing required FreeSurfer stats: {', '.join(missing)}.")
        sources = t1w_sources(Graph().parse(work_dir / "bids_nidm.ttl"), ids)
        derivatives = create_cde_graph()
        for subject in ids:
            derivatives += annotate(fs_root / subject, sources[subject])
            print(f"Annotated {subject}", flush=True)
        with staged_output(destination) as staged:
            derivatives.serialize(staged, format="turtle")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {destination} for {len(ids)} participants.")


if __name__ == "__main__":
    main()
