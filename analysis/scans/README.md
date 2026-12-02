# CAEN A5202 scan reference

Offline only. Use Python 3.12+, the repository requirements, and `pypdf==6.21.4`. Bias reduction also needs Node.js 18+.

## Fixed gains, sweep SiPM bias

```sh
python analysis/scans/bias_scan.py RUN_ROOT SCAN_DIRECTORY --out OUTPUT
```

Use a completed `results.json` and its archived `JanusHeadless_Run*/DataFiles/Run*_list.csv` and `Janus_Config.txt`. The reducer checks SHA-256 and complete 64-channel ADC frame membership, then analyzes the active channels 0–31. Run selection via repeatable `--run` accepts every available paired point and, optionally, a final PTRIG without TLOGIC. No files are written to the run archive. The PDF has summary, rate, pedestal width, scores, and both trigger types and gains at each voltage.

## Fixed SiPM bias, sweep gain

```sh
PYTHONPATH=analysis python analysis/scans/gain_scan.py ARCHIVE1.zip ARCHIVE2.zip --out OUTPUT --bias-v VOLTS --td-threshold DAC
```

On PowerShell: set `$env:PYTHONPATH = "analysis"` first. Supply the verified timing setup; old gain archives omit it. Each archive has `manifest.json` with `metadata` run entries and `runNN.adc.i16le` arrays in event × 64 channels × [HG, LG] order. Use archived matched PTRIG/TLOGIC pairs only. The script emits the 32-channel HEP plots, fit tables, a scan summary CSV and a bookmarked PDF. No raw data is committed here.

## Metrics

- SNR = (TLOGIC MIP MPV − matched PTRIG Gaussian-core mean) / PTRIG Gaussian-core σ, calculated per channel and summarized by gain.
- PTRIG tail % = fraction of ungated samples with at least two active HG channels each above their own pedestal mean +100 ADC. It is occupancy, not a false-trigger rate.
- Raw score = geometric mean of HG/LG 25th-percentile SNRs. Require ≥28 usable channels per gain. Weighted score = raw / (1 + tail % / 10). The bias report also shows a 5% half-weight sensitivity. The gain scan additionally retains the campaign's clip diagnostic.
- TLOGIC Hz = complete triggers / measured exposure. Clipping is a separate diagnostic. Keep summaries short and label gain, bias and actual timing threshold; PTRIG is not timing-threshold gated.

Use the installed [JANUS build manifest](../../janus/installed-build.json) and update it when the approved patched build or runner changes.
