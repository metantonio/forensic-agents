import json, sys
for p in sys.argv[1:]:
    d = json.load(open(p, encoding="utf-8"))
    print(f"\n=== Expediente {d['case_id']} ({d['dataset_kind']}) ===")
    for f in d["findings"]:
        print(f"- [{f['severity']:8s}] {f['agent']} :: {f['subject'][:40]} :: {f['title']}")
    ce = d["combined_evidence"]
    print("p combinado:", ce["p_combinado"], "| grado:", ce["grado_evidencia"],
          "| convergencia:", list(ce["convergencia_multiagente"].keys())[:5])