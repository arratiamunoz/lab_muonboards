# Headless bench reference

[Installed build](installed-build.json) records the JanusC/FERSlib hashes observed on the bench and the matching [file finalization patch](file-finalization/README.md). Source the vendor release via CAEN; do not copy or replace live binaries as part of offline analysis.

The first-party headless reference is [controller.py](controller.py) plus [headless_checkpoint.py](headless_checkpoint.py). The status writer uses the same bounded Windows sharing-lock retry as the gain scan recovery. The planner is a portable extraction of the matched pair, iBoot cycle and fixed-deadline checkpoint policy. Offline tests use synthetic data only.

The site adapter, private profile, device addresses and authentication stay on the authorized bench computer. The manifest fingerprints those first-party wrapper versions so an operator can compare the local code without exposing it publicly. Update this record and the portable code together after an authorized deployment. An existing verified PTRIG may be reused on resume; preserve partial files; use fresh run numbers; never cycle within a normal matched pair. Follow the [operations guide](README.md) for device, acquisition, bias and interlock verification.
