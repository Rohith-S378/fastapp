# Prescription text classifier pipeline

This package provides a shared JSONL contract and two model backends:

- Local TF-IDF word and character features with `LinearSVC`.
- Adaption training through the existing hosted service, plus inference through the configured hosted endpoint.

Only `ocr_text` is a prediction feature. Labels are targets; issue tags, noise tags, IDs, split names, and source type remain metadata. `eval.jsonl` is never exported for Adaption training or used by local cross-validation.

This classifier is a secondary triage signal only. It cannot approve medication, clear a deterministic safety block, or change prescribed instructions. A `VALID_IN_SCOPE` prediction is not clinical approval.

The supplied dataset is synthetic OCR-like text generated from a medicine catalog. It is not a substitute for held-out real prescription OCR data. The current data contains repeated OCR texts within splits; audit reports count them but do not remove records.

## Install local model dependencies

From the repository root in PowerShell:

```powershell
venv\Scripts\python.exe -m pip install -r scripts\ai\requirements-local-ml.txt
```

## Train and evaluate the local model

```powershell
venv\Scripts\python.exe -m scripts.ai.classifier_pipeline.cli train-local
```

This runs five-fold `StratifiedGroupKFold` on `train.jsonl`, grouping connected examples that share a template family or exact OCR text. It compares word-only, character-only, and combined TF-IDF with LinearSVC, selects by cross-validation macro F1, fits on the full training split, then evaluates once on `eval.jsonl`.

Artifacts are written to `artifacts/baseline/`:

- `linear_svc_pipeline.joblib`
- `metrics.json`
- `classification_report.json`
- `confusion_matrix.png`
- `misclassified_examples.csv`
- `model_metadata.json`

Run local inference on one or more OCR strings:

```powershell
venv\Scripts\python.exe -m scripts.ai.classifier_pipeline.cli predict-local --scores "Tab Medimol F Tablet 1-0-0 BD"
```

Decision scores are uncalibrated LinearSVC margins, not probabilities.

## Use Adaption with the shared dataset

Set `ADAPTION_API_KEY` in the repository `.env`, then export only training rows and start the existing Adaption training flow:

```powershell
venv\Scripts\python.exe -m scripts.ai.classifier_pipeline.cli train-adaption
```

For a comparable held-out evaluation, configure `ADAPTION_TRIAGE_ENDPOINT`, `ADAPTION_TRIAGE_MODEL`, and optionally `ADAPTION_TRIAGE_TOKEN` so the endpoint serves the checkpoint being measured, then run:

```powershell
venv\Scripts\python.exe -m scripts.ai.classifier_pipeline.cli evaluate --backend adaption
```

The Adaption checkpoint download and hosted inference endpoint are separate interfaces. The evaluation report records the backend, but the endpoint must be pointed at the intended trained model for results to describe that checkpoint.

## Run tests

```powershell
venv\Scripts\python.exe -m unittest discover -s scripts\ai\classifier_pipeline\tests -v
```
