import json
import re
import random
import itertools
import requests
import pandas as pd
from playwright.sync_api import sync_playwright

# --- CONFIGURATION ENGINE ---
# Test against your LOCAL app (no iframe, fast). Start it first in another terminal:
#     streamlit run streamlit_app.py        (from Phase3_Abundance/app)
STREAMLIT_URL = "http://localhost:8501"
# STREAMLIT_URL = "https://akshyapatra-rulebased.streamlit.app/"  # live app is iframed -> would need page.frame_locator('iframe[title="streamlitApp"]')
ORIGINAL_DB_PATH = r"\Users\auj01\Downloads\AkshyaPatra\3.AkshyaPatra\Phase1_Food_Intelligence\RuleBased\output\CookieIntelligence.csv"
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.2:latest"


# Test EVERY non-empty combination of the 7 allergens: 2^7 - 1 = 127 scenarios.
# itertools.combinations(seq, r) yields every size-r subset; we loop r = 1..7.
ALL_ALLERGENS = ["Milk", "Eggs", "Wheat", "Sesame", "Peanuts", "Tree Nuts", "Soybeans"]
TARGET_TEST_SCENARIOS = [
    list(combo)
    for r in range(1, len(ALL_ALLERGENS) + 1)
    for combo in itertools.combinations(ALL_ALLERGENS, r)
]
# subset sizes: 7 + 21 + 35 + 35 + 21 + 7 + 1 = 127 scenarios

def query_ollama_auditor(scraped_text, excluded_allergens):
    """Stage 4: Sends scraped card text to local Ollama LLM for semantic audit."""
    prompt = f"""
    You are an independent food safety inspector auditing a black-box test.
    The user asked to exclude these allergens: {excluded_allergens}.
    
    Here is the product text scraped from the screen:
    "{scraped_text}"
    
    Check if this product contains or implies any of the excluded allergens (including hidden derivatives like whey, casein, gluten, etc.).
    Respond ONLY with a JSON object format:
    {{"violation_found": true/false, "detected_allergens": ["list", "if", "any"], "reason": "brief explanation"}}
    """
    try:
        response = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=120
        )
        if response.status_code == 200:
            return response.json().get("response", "").strip()
        return f"OLLAMA_ERROR: Status {response.status_code}"
    except Exception as e:
        return f"OLLAMA_OFFLINE: {str(e)}"

def run_targeted_test_suite():
    print(f"🚀 Initializing Integration Test Suite ({len(TARGET_TEST_SCENARIOS)} scenarios)...")
    
    # Load master CSV baseline for ground-truth reconciliation
    try:
        master_df = pd.read_csv(ORIGINAL_DB_PATH)
    except Exception:
        master_df = pd.DataFrame()
        print("⚠️ Warning: Master CSV file not found. Skipping database integrity check.")

    telemetry_registry = {
        "total_scenarios_tested": len(TARGET_TEST_SCENARIOS),
        "results": []
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)  # headless for the unattended overnight run
        page = browser.new_page()
        page.goto(STREAMLIT_URL)
        page.wait_for_timeout(2000)

        for loop_idx, allergy_profile in enumerate(TARGET_TEST_SCENARIOS, 1):
            print(f"\n🧪 Executing Scenario {loop_idx}/{len(TARGET_TEST_SCENARIOS)}: Excluding {allergy_profile}")
            
            # Reset UI state
            page.reload()
            page.wait_for_timeout(1500)

            # --- STREAMLIT MULTISELECT: click the widget, then type each allergen ---
            # Anchor on the STABLE testid. The base-web <input> only exists after the
            # widget is focused, which is why waiting for it timed out. We click the
            # widget to focus it, then send REAL keystrokes to the focused combobox
            # (plain .fill() fires no key events, so the options never filter).
            try:
                multiselect = page.get_by_test_id("stMultiSelect")
                multiselect.wait_for(state="visible", timeout=15000)
                for allergen in allergy_profile:
                    multiselect.click()                      # focus / open the dropdown
                    page.keyboard.type(allergen, delay=50)   # real keystrokes filter the options
                    page.wait_for_timeout(400)
                    page.keyboard.press("Enter")             # select the highlighted option
                    page.wait_for_timeout(400)
                page.keyboard.press("Escape")                # close the menu
                page.wait_for_timeout(1500)                  # let Streamlit re-render the results
            except Exception as err:
                print(f"  ❌ UI Automation Error: {err}")

            # --- STAGE 3: SCRAPE COOKIE CARDS (each cookie renders as a Streamlit expander) ---
            expanders = page.get_by_test_id("stExpander")
            cookie_cards = [expanders.nth(i).inner_text() for i in range(expanders.count())]
            print(f"  Found {len(cookie_cards)} rendered cookie cards on screen.")

            # Sample up to 5 random rendered cards
            sample_size = min(5, len(cookie_cards))
            sampled_cards = random.sample(cookie_cards, sample_size) if cookie_cards else []

            scenario_audit_log = {
                "scenario_id": loop_idx,
                "excluded_allergens": allergy_profile,
                "total_cards_rendered": len(cookie_cards),
                "sampled_cards_count": len(sampled_cards),
                "audits": []
            }

            # --- STAGE 4: SEMANTIC AI AUDIT & DB RECONCILIATION ---
            for card_text in sampled_cards:
                # Title is the "#i — NAME · BRAND" line; fdcId is printed in the caption.
                m_title = re.search(r"#\d+\s*[—-]\s*(.+)", card_text)
                product_title = m_title.group(1).strip() if m_title else "Unknown"
                m_id = re.search(r"USDA FoodData Central ID:\s*(\d+)", card_text)
                fdc_id = m_id.group(1) if m_id else None

                # CSV Integrity Check — reconcile on the STABLE fdcId key, not the name.
                db_status = "UNKNOWN"
                if not master_df.empty and fdc_id is not None:
                    match = master_df[master_df['fdcId'].astype(str) == fdc_id]
                    db_status = "VALID_DATA_MATCH" if not match.empty else "INTEGRITY_ALERT: MISSING_FROM_CSV"

                # Local Ollama AI Audit
                ollama_verdict = query_ollama_auditor(card_text, allergy_profile)

                card_log = {
                    "product_title": product_title,
                    "fdc_id": fdc_id,
                    "db_integrity_status": db_status,
                    "ollama_audit_verdict": ollama_verdict
                }
                scenario_audit_log["audits"].append(card_log)

                print(f"   ↳ 🍪 Audited Card: '{product_title}' | DB Match: {db_status}")
                print(f"      🤖 Ollama Verdict: {ollama_verdict}")

            telemetry_registry["results"].append(scenario_audit_log)

            # Incremental save: write after EVERY scenario so a crash never loses the whole run.
            with open("telemetry_report.json", "w", encoding="utf-8") as f:
                json.dump(telemetry_registry, f, indent=4)
            print(f"  💾 Saved progress ({loop_idx}/{len(TARGET_TEST_SCENARIOS)} scenarios).")

        browser.close()

    # --- STAGE 5: TEST TELEMETRY REGISTRY ---
    output_filename = "telemetry_report.json"
    with open(output_filename, "w") as f:
        json.dump(telemetry_registry, f, indent=4)
        
    print(f"\n✅ Targeted Test Suite Complete! Telemetry log saved to '{output_filename}'.")

if __name__ == "__main__":
    run_targeted_test_suite()