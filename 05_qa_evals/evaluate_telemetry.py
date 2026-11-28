# -*- coding: utf-8 -*-
"""Evaluate telemetry_report.json: flatten to CSV and compute the filter success rate.

Run from this folder (05_qa_evals):  python evaluate_telemetry.py
Reads  telemetry_report.json  (produced by AkshyaPatra127Test.py)
Writes telemetry_summary.csv   and prints the headline metrics.
"""
import json, re
import pandas as pd
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "telemetry_report.json"
OUT_CSV = HERE / "telemetry_summary.csv"


def parse_verdict(v):
    """Return (violation_found: True/False/None, detected, reason, parse_status)."""
    if not isinstance(v, str):
        return None, "", "", "non-string"
    if v.startswith("OLLAMA_ERROR") or v.startswith("OLLAMA_OFFLINE"):
        return None, "", "", "ollama_error"
    m = re.search(r'"?violation_found"?\s*:\s*(true|false)', v, re.I)
    vf = None if not m else (m.group(1).lower() == "true")
    md = re.search(r'"?detected_allergens"?\s*:\s*\[([^\]]*)\]', v, re.I)
    detected = md.group(1).replace('"', '').strip() if md else ""
    mr = re.search(r'"?reason"?\s*:\s*"([^"]*)"', v, re.I)
    reason = mr.group(1) if mr else ""
    return vf, detected, reason, ("parsed" if vf is not None else "unparseable")


def main():
    data = json.loads(SRC.read_text(encoding="utf-8"))
    results = data.get("results", [])
    rows = []
    for r in results:
        for a in r.get("audits", []):
            vf, detected, reason, status = parse_verdict(a.get("ollama_audit_verdict", ""))
            rows.append({
                "scenario_id": r.get("scenario_id"),
                "excluded_allergens": ", ".join(r.get("excluded_allergens", [])),
                "total_cards_rendered": r.get("total_cards_rendered"),
                "product_title": a.get("product_title"),
                "fdc_id": a.get("fdc_id"),
                "db_integrity_status": a.get("db_integrity_status"),
                "violation_found": vf,
                "parse_status": status,
                "detected_allergens": detected,
                "reason": reason,
            })

    df = pd.DataFrame(rows)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8")

    parsed = df[df["parse_status"] == "parsed"]
    clean = int((parsed["violation_found"] == False).sum())
    leaks = int((parsed["violation_found"] == True).sum())
    errors = int((df["parse_status"] == "ollama_error").sum())
    success = round(100 * clean / (clean + leaks), 1) if (clean + leaks) else 0.0

    print(f"Scenarios completed : {len(results)} / {data.get('total_scenarios_tested')}")
    print(f"Cookies audited     : {len(df)}")
    print(f"PASS (no leak)      : {clean}")
    print(f"FAIL (flagged leak) : {leaks}")
    print(f"Auditor errors      : {errors}")
    print(f"FILTER SUCCESS RATE : {success}%  (pass / (pass+fail))")
    print(f"CSV written         : {OUT_CSV.name}")


if __name__ == "__main__":
    main()
