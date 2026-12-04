# Create the study NIDM graph

This workflow uses the existing BIDS T1 scans and FreeSurfer outputs for OpenNeuro ds004604 v2.0.0. The commands work from the project root with the following tools in the active Python environment. Python 3.12 was used for verification.

```console
python -m pip install "pynidm[tools]==5.0.0" "segstats_jsonld @ git+https://github.com/ReproNim/segstats_jsonld.git@70e4eb954ffe87d1b5180a4507b4b603946c8a04" jupyterlab
```

1. `python scripts/01_bids_to_nidm.py` reads the BIDS metadata and writes `derivatives/nidm/bids_nidm.ttl` with `pynidm bids2nidm`. It reads the age and sex concept mappings from the project's `participants.json` and disables interactive concept lookup. If the project contains Git-annex pointers, supply the path of a BIDS checkout with locally available T1 images using `--bids-root`. The script checks the scans before conversion to avoid checksums of pointer text.
2. `python scripts/02_annotate_freesurfer.py` uses the `segstats_jsonld` converter on the subjects in `participants.tsv` and writes `derivatives/nidm/freesurfer_nidm.ttl`. It uses the existing subject and T1 identifiers from step 1 and includes the FreeSurfer measurement definitions. `--freesurfer-root` points to another directory of processed subjects.
3. `python scripts/03_join_study_nidm.py` uses `pynidm concat` to write `study_nidm.ttl` at the project root. The FreeSurfer activities already reference the BIDS project, participants and T1 acquisitions, so concatenation carries those links into the study graph. The script verifies the links and checks for an `aseg.stats` collection for each participant before publishing the file.

All three scripts accept `--work-dir` for the intermediate files. If you rerun step 1, rerun step 2 before joining so the derivative graph uses the new BIDS identifiers. Step 3 accepts `--output` for a different destination.

## Brain volume regression

Open `scripts/regression_brainvolume_nidm.ipynb` in the same environment. It runs `brain_segmentation_nidm.sparql` locally on `study_nidm.ttl` and verifies the full cohort before fitting the models. It uses FreeSurfer's Brain Segmentation Volume (`BrainSegVol`) from `aseg.stats`. The graph query follows the segmentation provenance to each participant's source T1 scan. The notebook uses the three manuscript models, generates predictions and confidence intervals from the fitted models, and includes residual diagnostics.

Set `STUDY_NIDM_TTL` to the graph's path before starting Jupyter if you used a different output file in step 3.
