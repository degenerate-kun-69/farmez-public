# engines/deficiency_agent.py
"""
Compute nutrient deficiency amounts and categorize into low/medium/high
Thresholds (relative to stage requirement):
 - high: deficiency% >= 25%
 - medium: 10% <= deficiency% < 25%
 - low: deficiency% < 10%
"""

def compute_deficiency(soil_vals: dict, crop_req: dict):
    # soil_vals contains N,P,K (current)
    # crop_req contains 'stage_req' with N,P,K needed for that stage
    stage_req = crop_req['stage_req']
    result = {}
    for nut in ['N','P','K']:
        required = stage_req.get(nut, 0) or 0
        present = soil_vals.get(nut, 0) or 0
        deficiency_amount = max(required - present, 0)  # kg/ha
        # avoid division by zero
        if required <= 0:
            pct = 0.0
        else:
            pct = deficiency_amount / required
        if pct >= 0.25 and deficiency_amount > 0:
            level = 'high'
        elif pct >= 0.10 and deficiency_amount > 0:
            level = 'medium'
        elif deficiency_amount > 0:
            level = 'low'
        else:
            level = 'none'
        result[nut] = {
            "required": required,
            "present": present,
            "deficiency_kg_per_ha": round(deficiency_amount, 2),
            "deficiency_pct": round(pct*100, 1),
            "level": level
        }
    return result
