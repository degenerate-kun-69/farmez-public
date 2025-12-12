# engines/llm_agent.py
def build_advisory(context):
    """
    context: dict with keys:
     - crop, stage, soil_type, pH, deficiency_summary,
     - fertilizer_recommendations (list of dicts from quantity_agent),
     - timing (list of dicts)
    """
    lines = []
    lines.append(f"Crop: {context['crop'].title()}, Stage: {context['stage'].title()}")
    lines.append(f"Soil type: {context['soil_type']}, pH: {context['pH']}")
    lines.append("Nutrient deficiency summary:")
    for nut, info in context['deficiency_summary'].items():
        lines.append(f" - {nut}: {info['level']} (deficit {info['deficiency_kg_per_ha']} kg/ha, {info['deficiency_pct']}%)")
    lines.append("\nRecommended fertilizers and dosages:")
    for rec in context['fertilizer_recommendations']:
        if rec['kg_per_ha'] <= 0:
            continue
        lines.append(f" - {rec['fertilizer'].upper()}: {rec['kg_per_ha']} kg/ha (priority nutrient: {rec['priority_nutrient']})")
    lines.append("\nTiming & safety advice:")
    for t in context['timing']:
        lines.append(f" - {t['message']}")
    lines.append("\nNotes:")
    lines.append(" - Follow split application as suggested. Adjust based on localized farmer practice and soil tests.")
    return "\n".join(lines)
