# engines/timing_agent.py
def timing_advice(fertilizer_rec, rainfall_24h, temp, humidity):
    """
    Simple rules:
      - If delay flag true -> advise to delay until no heavy rain
      - If rainfall > 30mm -> advise to avoid application
      - If wind or temp extremes (we don't have wind) -> basic checks
    """
    advice = []
    for rec in fertilizer_rec:
        fert = rec.get('fertilizer')
        if rec.get('delay'):
            advice.append({
                "fertilizer": fert,
                "action": "delay",
                "message": f"Delay application of {fert} due to expected heavy rain in next 24h."
            })
        else:
            if rainfall_24h > 30:
                advice.append({
                    "fertilizer": fert,
                    "action": "avoid",
                    "message": f"Avoid applying {fert} now; heavy rain expected."
                })
            else:
                # default: apply within 24-48 hours, or split if large quantity
                q = rec.get('kg_per_ha', 0)
                if q > 100:
                    schedule = "split into 2 applications over 7-10 days"
                else:
                    schedule = "apply within next 24-48 hours"
                advice.append({
                    "fertilizer": fert,
                    "action": "apply",
                    "message": f"Apply {q} kg/ha of {fert}. Suggested: {schedule}."
                })
    return advice
