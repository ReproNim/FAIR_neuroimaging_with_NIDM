"""Shared paths and RDF checks for the ds004604 study workflow."""

import csv
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import NamedTuple

from rdflib import Graph, Namespace, RDF

ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = ROOT / "derivatives" / "nidm"
NIDM = Namespace("http://purl.org/nidash/nidm#")
NDAR = Namespace("https://ndar.nih.gov/api/datadictionary/v2/dataelement/")
NFO = Namespace("http://www.semanticdesktop.org/ontologies/2007/03/22/nfo#")
PROV = Namespace("http://www.w3.org/ns/prov#")
DCT = Namespace("http://purl.org/dc/terms/")


class SourceScan(NamedTuple):
    project: object
    subject: object
    subject_id: object
    acquisition: object
    scan: object
    filename: object


def participant_ids(bids_root):
    with (bids_root / "participants.tsv").open(encoding="utf-8-sig", newline="") as file:
        ids = [row["participant_id"] for row in csv.DictReader(file, delimiter="\t")]
    if (
        not ids
        or len(ids) != len(set(ids))
        or any(not re.fullmatch(r"sub-[a-zA-Z0-9]+", subject) for subject in ids)
    ):
        raise ValueError("Expected nonempty, unique BIDS participant IDs in participants.tsv.")
    return sorted(ids)


def t1w_name(subject):
    return f"{subject}_T1w.nii.gz"


def run_tool(name, *args):
    executable = shutil.which(name)
    if executable is None:
        raise ValueError(f"{name} is unavailable. Activate the environment in README_nidm_workflow.md.")
    result = subprocess.run([executable, *map(str, args)])
    if result.returncode:
        raise ValueError(f"{name} exited with status {result.returncode}.")


@contextmanager
def staged_output(destination):
    """Publish a complete file only after its stage and checks succeed."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".nidm-") as folder:
        staged = Path(folder) / destination.name
        yield staged
        staged.replace(destination)


def t1w_sources(graph, ids):
    projects = set(graph.subjects(RDF.type, NIDM.Project))
    if len(projects) != 1:
        raise ValueError("Expected exactly one NIDM project in the BIDS graph.")
    project = projects.pop()
    sources = {}
    rows = graph.query("""
        PREFIX nidm: <http://purl.org/nidash/nidm#>
        PREFIX ndar: <https://ndar.nih.gov/api/datadictionary/v2/dataelement/>
        PREFIX nfo: <http://www.semanticdesktop.org/ontologies/2007/03/22/nfo#>
        PREFIX prov: <http://www.w3.org/ns/prov#>
        SELECT DISTINCT ?subject ?id ?acquisition ?scan ?filename WHERE {
            ?scan a nidm:AcquisitionObject ;
                nidm:hadAcquisitionModality nidm:MagneticResonanceImaging ;
                nidm:hadImageUsageType nidm:Anatomical ;
                nfo:filename ?filename ;
                prov:wasGeneratedBy ?acquisition .
            ?acquisition prov:qualifiedAssociation/prov:agent ?subject .
            ?subject ndar:src_subject_id ?id .
        }
    """)
    for row in rows:
        subject = "sub-" + str(row.id).removeprefix("sub-")
        if subject in ids and str(row.filename).replace("\\", "/").split("/")[-1] == t1w_name(subject):
            if subject in sources:
                raise ValueError(f"Multiple matching T1 acquisitions for {subject}.")
            sources[subject] = SourceScan(project, row.subject, row.id, row.acquisition, row.scan, row.filename)
    missing = sorted(set(ids) - sources.keys())
    if missing:
        raise ValueError(f"No matching NIDM T1 acquisition for {', '.join(missing)}.")
    return sources


def check_freesurfer_links(graph, sources):
    """Check every FreeSurfer activity and ensure every subject has an aseg result."""
    source_by_scan = {source.scan: source for source in sources.values()}
    participants_with_aseg = set()
    collections = set(graph.subjects(RDF.type, NIDM.FSStatsCollection))
    activities = set()
    for collection in collections:
        activity = graph.value(collection, PROV.wasGeneratedBy, any=False)
        scan = graph.value(activity, PROV.used, any=False) if activity is not None else None
        if scan not in source_by_scan:
            raise ValueError(f"FreeSurfer collection {collection} lacks its expected T1 link. Rerun steps 1 and 2.")
        source = source_by_scan[scan]
        agents = {
            agent
            for association in graph.objects(activity, PROV.qualifiedAssociation)
            for agent in graph.objects(association, PROV.agent)
        }
        if source.subject not in agents:
            raise ValueError(f"FreeSurfer collection {collection} is associated with the wrong participant.")
        sessions = graph.objects(activity, DCT.isPartOf)
        if not any((session, DCT.isPartOf, source.project) in graph for session in sessions):
            raise ValueError(f"FreeSurfer collection {collection} is outside the BIDS project.")
        cmdline = graph.value(activity, Namespace("https://surfer.nmr.mgh.harvard.edu/").cmdline)
        if cmdline and "stats/aseg.stats" in str(cmdline).split():
            participants_with_aseg.add(source.subject)
        activities.add(activity)
    missing = sorted(str(source.subject_id) for source in sources.values() if source.subject not in participants_with_aseg)
    if missing:
        raise ValueError(f"No linked aseg.stats collection for {', '.join(missing)}.")
    return len(activities)
