# Akshaya Patra — Automated QA & Evaluation Suite

An automated, **black-box** test suite that independently verifies the Akshaya Patra cookie filter — the feature that helps people with food allergies find products they can safely eat. A missed allergen is a **safety** failure, not just a bug, so this suite measures how far the filter can actually be trusted.

![How the allergen filter is tested](images/qa-pipeline.png)

## Results — latest full run
| Metric | Result |
|---|---|
| Scenarios (every allergen combination, 2⁷−1) | **127 / 127 completed** |
| Cookies independently audited | **621** |
| **Filter success rate** (auditor agreed with the filter) | **85.4%** (525 / 615) |
| Potential allergen leaks flagged for review | **90 (~15%)** |
| Data integrity (reconciled to source USDA data) | **99.7%** (619 / 621) |

> **Read this honestly:** the 85.4% is *agreement with an un-vetted local LLM, not ground truth.* The 90 flags are **review candidates, not confirmed defects** — the point of the suite is to narrow thousands of products down to a short, prioritized list a human can actually check.

## Next step (work in progress)
Swap the local **Ollama** auditor for **NVIDIA NIM (cloud inference)** — same free tier, far faster — so the full suite runs in **minutes instead of ~2 days**. Source data to be versioned on Hugging Face. (See `System_Vision_and_Workflow.md`.)

## Files
| File | What it is |
|---|---|
| `AkshyaPatra127Test.py` | test harness — scenario generator + Playwright automation + Ollama auditor |
| `telemetry_report.json` | raw run output (every scenario, cookie, and verdict) |
| `evaluate_telemetry.py` | recomputes the success rate from the raw data |
| `telemetry_summary.csv` | flattened results, 621 rows |
| `testingdesign.md` | system-design write-up |

---
*AI auditor responses can contain mistakes and are not medical advice — this is a screening tool to prioritize human review, not a substitute for expert verification.*
