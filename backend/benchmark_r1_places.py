from pathlib import Path
from nlu import build_gazetteer_text, resolve_landmarks

# 40 spoken Telugu, Hindi, Tenglish, Hinglish & phonetic village queries
TEST_CASES = [
    # --- Telugu Script (12) ---
    ("లాలాచెరువు వెళ్ళాలి", "lalacheruvu"),
    ("దివాన్ చెరువు ఎలా వెళ్ళాలి", "divancheruvu"),
    ("రాజానగరం వెళ్ళాలి", "rajanagaram"),
    ("గండేపల్లి బస్ స్టాప్", "gandepalli"),
    ("రామేశంపేట ఎలా వెళ్ళాలి", "rameswarampeta"),
    ("సురంపాలెం గేట్ వెళ్ళాలి", "surampalem_stop"),
    ("ఆదిత్య యూనివర్సిటీ కి ఎలా వెళ్ళాలి", "aditya_uni"),
    ("ఆదిత్య ఇంజనీరింగ్ కాలేజ్", "aditya_aec"),
    ("రాజమండ్రి ఆర్టీసీ కాంప్లెక్స్", "rjy_rtc"),
    ("రాజానగరం సెంటర్ కి బస్సు", "rajanagaram"),
    ("గండేపల్లి గ్రామం వెళ్ళాలి", "gandepalli"),
    ("సురంపాలెం బస్ స్టాప్", "surampalem_stop"),

    # --- Hindi Script (10) ---
    ("लालाचेरुवु जाना है", "lalacheruvu"),
    ("दिवांचेरुवु कैसे जाएं", "divancheruvu"),
    ("राजनगरम जाना है", "rajanagaram"),
    ("गंडेपल्ली गांव कैसे जाएं", "gandepalli"),
    ("रामेश्वरमपेटा जाना है", "rameswarampeta"),
    ("सुरमपालेम बस स्टॉप जाना है", "surampalem_stop"),
    ("आदित्य यूनिवर्सिटी कैसे जाएं", "aditya_uni"),
    ("आदित्य इंजीनियरिंग कॉलेज", "aditya_aec"),
    ("राजामंड्री बस स्टैंड जाना है", "rjy_rtc"),
    ("आदित्य मेन गेट तक रास्ता", "surampalem_stop"),

    # --- Tenglish / Hinglish / Colloquial & Phonetic Variants (18) ---
    ("lalacheruvu ki ela vellali", "lalacheruvu"),
    ("lala cheruvu junction", "lalacheruvu"),
    ("diwancheruvu stop ki vellali", "divancheruvu"),
    ("divanchervu jana hai", "divancheruvu"),
    ("rajanagaram center ki bus", "rajanagaram"),
    ("rajanagram se jana hai", "rajanagaram"),
    ("gandepalli village ki ela vellali", "gandepalli"),
    ("gandepally stop", "gandepalli"),
    ("gandipalli bus", "gandepalli"),
    ("ramesampeta ki ela vellali", "rameswarampeta"),
    ("rameswarampet jana hai", "rameswarampeta"),
    ("surampalem x road", "surampalem_stop"),
    ("surampallem gate", "surampalem_stop"),
    ("aditya college ki ela vellali", "aditya_uni"),
    ("hackathon venue route", "aditya_uni"),
    ("aditya buses ground", "aditya_aec"),
    ("aec campus ki vellali", "aditya_aec"),
    ("rajamahendravaram bus stand", "rjy_rtc"),
]


def run_benchmark():
    gazetteer = build_gazetteer_text("corridor_data_enriched.json")
    passed = 0
    rows = []

    for i, (query, expected) in enumerate(TEST_CASES, start=1):
        try:
            intent = resolve_landmarks(query, gazetteer, use_llm_fallback=False)
            got = intent.dest_id
            ok = got == expected
        except Exception as e:
            got = f"ERROR: {e}"
            ok = False

        if ok:
            passed += 1
        rows.append((i, query, expected, got, "PASS" if ok else "FAIL"))

    total = len(TEST_CASES)
    accuracy = (passed / total) * 100
    status = "PASS (>= 85%)" if accuracy >= 85.0 else "FAIL (< 85%)"

    print(f"\nR1 Place Matching Benchmark: {passed}/{total} ({accuracy:.1f}%) — {status}\n")
    for idx, q, exp, got, res in rows:
        if res == "FAIL":
            print(f"  [FAIL] #{idx}: '{q}' | expected={exp} | got={got}")

    # Save Markdown evidence report for MC-2
    report_path = Path("../docs/r1_place_accuracy_report.md")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    md = [
        "# R1 Voice Place-Matching Accuracy Report (HWA26-L43L)",
        "",
        f"- **Test Cases:** {total} spoken Telugu, Hindi, Tenglish & Hinglish village/landmark queries",
        f"- **Matched Correctly:** {passed}/{total}",
        f"- **Accuracy:** **{accuracy:.1f}%** (Target: >= 85.0%)",
        f"- **Verdict:** **{status}**",
        "",
        "| # | Spoken Query | Expected Stop | Matched Stop | Result |",
        "|---|---|---|---|---|",
    ]
    for idx, q, exp, got, res in rows:
        md.append(f"| {idx} | {q} | `{exp}` | `{got}` | {res} |")

    report_path.write_text("\n".join(md), encoding="utf-8")
    print(f"Saved MC-2 report to {report_path.resolve()}")


if __name__ == "__main__":
    run_benchmark()