# engines/quantity_agent.py
from utils.kb_loader import load_fertilizer_kb, load_crop_kb
FERT_KB = load_fertilizer_kb()
CROP_KB = load_crop_kb()

def compute_fertilizer_quantity(fertilizer_key, deficiency_summary, soil_type, stage, rainfall_24h, crop=None):
    """
    Returns required kg/ha for the given fertilizer to address the deficiency.
    Approach:
      - If fertilizer provides multiple nutrients, compute kg needed to fill the highest-priority nutrient
      - Adjust for soil type (sandy -> +15% loss), rainfall (if heavy -> reduce and delay), splits
      - If no deficiency, provide maintenance fertilization based on crop stage requirements
    """
    kb = FERT_KB[fertilizer_key]
    comp = kb.get('composition', {})
    # Determine target nutrient to satisfy: pick nutrient where comp>0 and deficiency is highest (by pct)
    candidate_nuts = [n for n in ['N','P','K'] if comp.get(n,0) > 0]
    if not candidate_nuts:
        return {"fertilizer": fertilizer_key, "kg_per_ha": 0, "reason": "no macro composition found"}

    # find nutrient with largest (def pct * def kg) -> priority
    priority = None
    priority_score = -1
    for n in candidate_nuts:
        info = deficiency_summary[n]
        score = info['deficiency_kg_per_ha']  # absolute deficiency kg/ha
        if score > priority_score:
            priority_score = score
            priority = n

    # If no deficiency for any priority nutrient, use crop stage requirements for maintenance
    is_maintenance = False
    if priority is None or deficiency_summary[priority]['level'] == 'none':
        if crop and crop in CROP_KB:
            # Use crop stage requirements as maintenance target
            crop_req = CROP_KB[crop]
            stage_req = crop_req.get('nutrient_requirement_kg_per_hectare', {}).get('stages', {}).get(stage, {})
            if stage_req:
                # Find the nutrient this fertilizer provides that has a stage requirement
                for n in candidate_nuts:
                    if stage_req.get(n, 0) > 0:
                        priority = n
                        priority_score = stage_req[n]
                        is_maintenance = True
                        break
        if not is_maintenance:
            return {"fertilizer": fertilizer_key, "kg_per_ha": 0, "reason": "no deficiency or stage requirement for fertilizer nutrients"}

    # kg fertilizer = needed_nutrient_kg / (percent_nutrient / 100)
    if is_maintenance:
        needed_nutrient_kg = priority_score  # Use stage requirement directly for maintenance
    else:
        needed_nutrient_kg = deficiency_summary[priority]['deficiency_kg_per_ha']

    fert_percent = comp.get(priority, 0)
    if fert_percent <= 0:
        return {"fertilizer": fertilizer_key, "kg_per_ha": 0, "reason": f"{fertilizer_key} doesn't supply {priority}"}

    raw_qty = needed_nutrient_kg / (fert_percent / 100.0)

    # adjustments
    adj = 1.0
    soil_type_lower = soil_type.lower()
    if 'sandy' in soil_type_lower:
        adj += 0.15  # leaching losses
    if 'clay' in soil_type_lower:
        adj -= 0.05  # more retention

    # rainfall adjustment: if rainfall predicted > 20 mm in next 24h, we recommend delay instead of reducing too much.
    delay = False
    if rainfall_24h >= 20:
        # for N top-dressers like urea, we prefer to delay and advise split application
        if fertilizer_key in ['urea','neem_coated_urea','usg','nano_urea']:
            delay = True
        else:
            # reduce slightly to avoid wash-off
            adj -= 0.10

    final_qty = max(round(raw_qty * adj, 2), 0)
    return {
        "fertilizer": fertilizer_key,
        "kg_per_ha": final_qty,
        "raw_qty": round(raw_qty,2),
        "adjustment_factor": round(adj,2),
        "delay": delay,
        "priority_nutrient": priority,
        "is_maintenance": is_maintenance
    }
