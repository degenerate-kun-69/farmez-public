# main.py
from engines.sensor_agent import get_manual_input
from engines.crop_agent import get_crop_requirement
from engines.deficiency_agent import compute_deficiency
from engines.selection_agent import select_top_fertilizers
from engines.quantity_agent import compute_fertilizer_quantity
from engines.timing_agent import timing_advice
from engines.llm_agent import build_advisory


def orchestrate():
    ctx = get_manual_input()
    crop = ctx["crop"]
    stage = ctx["stage"]
    soil_type = ctx["soil_type"]
    # 1. crop requirement
    crop_info = get_crop_requirement(crop, stage)
    # 2. deficiency detection
    soil_vals = {"N": ctx["N"], "P": ctx["P"], "K": ctx["K"]}
    deficiency = compute_deficiency(soil_vals, crop_info)
    print("\nDeficiency detection result:")
    for k, v in deficiency.items():
        print(
            f" {k}: {v['level']} ({v['deficiency_kg_per_ha']} kg/ha missing, {v['deficiency_pct']}%)"
        )
    # 3. fertilizer selection (top candidates)
    candidates = select_top_fertilizers(
        deficiency, crop, soil_type, ctx["pH"], stage, top_k=4
    )
    print("\nTop fertilizer candidates (scored):")
    for fert, sc in candidates:
        print(f" - {fert} (score {sc})")
    # 4. quantity calculation for each candidate
    recs = []
    for fert, sc in candidates:
        q = compute_fertilizer_quantity(
            fert, deficiency, soil_type, stage, ctx["rainfall_24h"]
        )
        recs.append(q)
    # 5. timing advice
    timing = timing_advice(recs, ctx["rainfall_24h"], ctx["temp"], ctx["humidity"])
    # 6. final advisory (LLM wrapper)
    context = {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "pH": ctx["pH"],
        "deficiency_summary": deficiency,
        "fertilizer_recommendations": recs,
        "timing": timing,
    }
    advisory = build_advisory(context)
    print("\n\n=== FINAL ADVISORY ===\n")
    print(advisory)


if __name__ == "__main__":
    orchestrate()
