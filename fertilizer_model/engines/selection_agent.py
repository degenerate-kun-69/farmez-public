# engines/selection_agent.py
from utils.kb_loader import load_fertilizer_kb
import math

FERT_KB = load_fertilizer_kb()

# Simple mapping: nutrient -> candidate fertilizers
DEFICIENCY_MAP = {
    "N": ["urea", "neem_coated_urea", "ammonium_sulphate", "npk_20_20_0"],
    "P": ["dap", "ssp", "npk_12_32_16", "npk_14_35_14", "npk_10_26_26"],
    "K": ["mop", "sop", "npk_10_26_26", "npk_12_32_16"]
}

def score_fertilizer(fert_key, deficiency_summary, crop, soil_type, ph, stage):
    """Return a numeric score for a fertilizer given the context."""
    kb = FERT_KB[fert_key]
    score = 0
    comp = kb.get('composition', {})

    # match nutrient needs
    for nut in ['N','P','K']:
        level = deficiency_summary[nut]['level']
        if level in ('high','medium') and comp.get(nut,0) > 0:
            score += 3 if level == 'high' else 1.5

    # crop preference (if fertilizer recommended for crop)
    if crop.lower() in [c.lower() for c in kb.get('recommended_crops', [])]:
        score += 1

    # soil type preference (prefer if listed)
    suits = kb.get('suitable_soil_types', [])
    if 'all' in suits or soil_type.lower() in [s.lower() for s in suits]:
        score += 0.5

    # stage preference
    if stage in kb.get('best_usage_stage', []):
        score += 0.5

    # pH-based crude adjustments (avoid extremes)
    if ph < 5.5 and fert_key == 'ammonium_sulphate':
        # ammonium sulphate may acidify further; small penalty
        score -= 0.3
    if ph > 8.0 and fert_key == 'urea':
        score -= 0.5

    return score

def select_top_fertilizers(deficiency_summary, crop, soil_type, ph, stage, top_k=3):
    # gather candidate fertilizers from nutrients that are medium/high
    candidates = set()
    for nut, info in deficiency_summary.items():
        if info['level'] in ('high', 'medium'):
            candidates.update(DEFICIENCY_MAP.get(nut, []))

    # if nothing is deficient, suggest balanced or organic options
    if not candidates:
        candidates.update(['fym','vermicompost','npk_20_20_0'])

    # score candidates
    scored = []
    for fert in candidates:
        if fert not in FERT_KB:
            continue
        sc = score_fertilizer(fert, deficiency_summary, crop, soil_type, ph, stage)
        scored.append((fert, round(sc, 2)))
    # sort descending
    scored_sorted = sorted(scored, key=lambda x: x[1], reverse=True)
    return scored_sorted[:top_k]
