# engines/crop_agent.py
from utils.kb_loader import load_crop_kb

CROP_KB = load_crop_kb()

def get_crop_requirement(crop_name, stage):
    crop = CROP_KB.get(crop_name.lower())
    if not crop:
        raise ValueError(f"Unknown crop: {crop_name}")
    stages = crop["nutrient_requirement_kg_per_hectare"]["stages"]
    req_stage = stages.get(stage)
    if req_stage is None:
        raise ValueError(f"Unknown stage '{stage}' for crop {crop_name}")
    return {
        "total": crop["nutrient_requirement_kg_per_hectare"]["total"],
        "stage_req": req_stage,
        "soil_preference": crop["soil_preference"]
    }
