# Optional verification tools

These files check the probability calculations, shared decoder inputs, correction
handling and report controls. They are useful after code changes, but you do not
need to read them to understand or run the study.

From the Research folder:

```powershell
.\.venv\Scripts\python.exe -B .\verification\run_checks.py
```

For the report controls, if Node.js is installed:

```powershell
node verification/check_report_controls.cjs results/decoder_comparison/latency_report.html
```

The JavaScript check uses a simulated DOM. It is not a browser rendering test.
