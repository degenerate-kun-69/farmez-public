"""RAG evaluation metrics dashboard on http://localhost:9071."""

import io
import os
import re
import copy
import subprocess
from datetime import datetime, timezone
from statistics import mean
from typing import Any, Dict, List, Tuple

from flask import Flask, Response, jsonify, request

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    from litellm import completion
except Exception:  # pragma: no cover - dependency may be missing locally
    completion = None

try:
    from ragas import evaluate
    from ragas.llms import llm_factory
    from ragas.metrics import (
        faithfulness,
        context_precision,
        context_recall,
        answer_relevancy,
    )
    from ragas.embeddings.base import embedding_factory
    from datasets import Dataset
    from openai import OpenAI
except Exception:  # pragma: no cover - dependency may be missing locally
    evaluate = None
    llm_factory = None
    faithfulness = None
    context_precision = None
    context_recall = None
    answer_relevancy = None
    embedding_factory = None
    Dataset = None
    OpenAI = None

from dataloader import (
    FertilizerDataset,
    Sensor,
    load_npk_composition,
    get_weather_info_from_sensor,
    get_fertilizer_recommendation_from_data,
)

app = Flask(__name__)

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
MODEL_NAME = os.environ.get("RAG_EVAL_MODEL", "ollama/gpt-oss:20b")

DATASET_PATH = "data/fertilizer_dataset.csv"
NPK_DATA_PATH = "data/fertilizer_npk_values.json"
UPDATE_INTERVAL = 900
CACHE_TTL_SECONDS = 60

STANDARD_SCENARIO = {
    "crop": "Wheat",
    "soil_type": "Loamy",
    "temperature": 32.0,
    "humidity": 30.0,
    "moisture": 44.0,
    "nitrogen": 8.0,
    "phosphorous": 8.0,
    "potassium": 14.0,
}

STANDARD_USER_PROMPT = (
    "give me fertilizer recommendations for my crop with crop being wheat, "
    "NPK values 8,8,14, temp 32C, humidity 30% and soil moisture 44%"
)

EVAL_PROMPTS = [
    {
        "question": STANDARD_USER_PROMPT,
        "ground_truth": (
            "Return a fertilizer recommendation grounded in wheat context with "
            "N=8, P=8, K=14, temperature 32C, humidity 30%, and soil moisture 44%."
        ),
    },
    {
        "question": "Summarize current weather, soil moisture and crop type in 3 bullet points.",
        "ground_truth": "Include temperature, humidity, moisture, soil type, and crop type from tool output.",
    },
    {
        "question": "What fertilizer is recommended right now, and what NPK composition should I use?",
        "ground_truth": "Use the exact fertilizer recommendation and NPK composition from tool output.",
    },
    {
        "question": "Give a 7-day fertilizer application schedule with weather precautions.",
        "ground_truth": "Use day-wise schedule with precautions from the application schedule tool output.",
    },
    {
        "question": "What environmental safeguards should I follow while applying fertilizer?",
        "ground_truth": "Mention buffer zone, runoff prevention, and sustainable usage guidance from tools/context.",
    },
    {
        "question": "Provide a concise action plan combining weather, recommendation, and schedule.",
        "ground_truth": "Combine weather data, fertilizer recommendation, and schedule into one grounded plan.",
    },
]

_METRICS_CACHE: Dict[str, Dict[str, Any]] = {}


def get_available_models() -> List[str]:
    """Return local Ollama model names (best-effort)."""
    try:
        result = subprocess.run(
            ["ollama", "list"], capture_output=True, text=True, check=False
        )
        if result.returncode != 0 or not result.stdout.strip():
            return [MODEL_NAME]

        models: List[str] = []
        lines = result.stdout.splitlines()
        for line in lines[1:]:
            line = line.strip()
            if not line:
                continue
            model = line.split()[0]
            if model:
                models.append(model)

        if not models:
            return [MODEL_NAME]
        return models
    except Exception:
        return [MODEL_NAME]


def _model_for_litellm(model_name: str) -> str:
    model_name = (model_name or "").strip()
    if not model_name:
        return MODEL_NAME
    if "/" in model_name:
        return model_name
    return f"ollama/{model_name}"


def _model_for_openai(model_name: str) -> str:
    model_name = (model_name or "").strip()
    if not model_name:
        return MODEL_NAME.removeprefix("ollama/")
    return model_name.removeprefix("ollama/")


def get_default_setup() -> Dict[str, Any]:
    """Expose hardcoded prompt and scenario used by evaluation."""
    return {
        "default_model": MODEL_NAME,
        "available_models": get_available_models(),
        "standard_prompt": STANDARD_USER_PROMPT,
        "scenario": STANDARD_SCENARIO,
    }


def _norm_words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _overlap_score(a: str, b: str) -> float:
    wa = set(_norm_words(a))
    wb = set(_norm_words(b))
    if not wa:
        return 0.0
    return len(wa & wb) / len(wa)


def _safe_mean(values: List[float]) -> float:
    return mean(values) if values else 0.0


def _usage_value(usage_obj: Any, key: str) -> int:
    value = getattr(usage_obj, key, None)
    if value is None and isinstance(usage_obj, dict):
        value = usage_obj.get(key, 0)
    return int(value or 0)


def _collect_tool_values() -> Dict[str, str]:
    dataset = FertilizerDataset(DATASET_PATH, UPDATE_INTERVAL)
    npk_data = load_npk_composition(NPK_DATA_PATH)

    scenario = STANDARD_SCENARIO
    crop = scenario["crop"]
    soil_type = scenario["soil_type"]
    temperature = float(scenario["temperature"])
    humidity = float(scenario["humidity"])
    moisture = float(scenario["moisture"])
    nitrogen = float(scenario["nitrogen"])
    phosphorous = float(scenario["phosphorous"])
    potassium = float(scenario["potassium"])

    recommendation_text = "No recommendation available for the provided scenario."
    if dataset.df is not None and len(dataset.df) > 0:
        df = dataset.df.copy()
        crop_df = df[df["Crop Type"].str.lower() == crop.lower()]
        search_df = crop_df if len(crop_df) > 0 else df
        search_df = search_df.copy()
        search_df["distance"] = (
            ((search_df["Temperature"] - temperature) / 10.0) ** 2
            + ((search_df["Humidity"] - humidity) / 20.0) ** 2
            + ((search_df["Moisture"] - moisture) / 20.0) ** 2
            + ((search_df["Nitrogen"] - nitrogen) / 15.0) ** 2
            + ((search_df["Phosphorous"] - phosphorous) / 15.0) ** 2
            + ((search_df["Potassium"] - potassium) / 15.0) ** 2
        )
        best_match = search_df.loc[search_df["distance"].idxmin()]

        fert_name = str(best_match["Fertilizer Name"])
        recommendation_text = (
            f"Recommended Fertilizer: {fert_name}\n"
            f"Suggested NPK target (input): N={nitrogen:.0f}, P={phosphorous:.0f}, K={potassium:.0f}\n"
            f"Matched record crop: {best_match['Crop Type']}, soil: {best_match['Soil Type']}\n"
            f"Matched record values: Temperature={float(best_match['Temperature']):.1f}C, "
            f"Humidity={float(best_match['Humidity']):.1f}%, Moisture={float(best_match['Moisture']):.1f}%\n"
            f"Matched record NPK: N={float(best_match['Nitrogen']):.0f}, "
            f"P={float(best_match['Phosphorous']):.0f}, K={float(best_match['Potassium']):.0f}"
        )

    outputs: Dict[str, str] = {}
    outputs["GetWeatherInfo"] = (
        f"Current scenario weather and field status:\n"
        f"- Crop: {crop}\n"
        f"- Soil Type: {soil_type}\n"
        f"- Temperature: {temperature:.1f}C\n"
        f"- Humidity: {humidity:.1f}%\n"
        f"- Soil Moisture: {moisture:.1f}%\n"
        f"- Soil NPK: N={nitrogen:.0f}, P={phosphorous:.0f}, K={potassium:.0f}"
    )

    outputs["GetFertilizerRecommendation"] = recommendation_text

    outputs["GetApplicationSchedule"] = f"""Fertilizer Application Schedule (Next 7 Days):
• Crop: {crop}
• Temperature: {temperature:.1f}C
• Humidity: {humidity:.1f}%
• Soil Moisture: {moisture:.1f}%
• NPK target: N={nitrogen:.0f}, P={phosphorous:.0f}, K={potassium:.0f}
• Best Time: Early morning (6-8 AM) or Late evening (4-6 PM)
• Precautions: Avoid heavy rain, apply during cool hours, maintain waterbody buffer."""

    outputs["GetEnvironmentalImpactInfo"] = (
        "Maintain 10m buffer from water bodies, avoid over-application, "
        "prevent nutrient runoff, and prefer sustainable application timing."
    )
    outputs["StandardUserPrompt"] = STANDARD_USER_PROMPT
    return outputs


def _call_model(question: str, context: str, model_name: str) -> Tuple[str, Dict[str, int], str]:
    if completion is None:
        return (
            "litellm not installed. Install litellm to run model-based evaluation.",
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "litellm_missing",
        )

    messages = [
        {
            "role": "system",
            "content": (
                "You are evaluating RAG quality. Use only provided context. "
                "Prioritize factual accuracy, completeness, and grounded answers. "
                "If data is unavailable in context, clearly say so."
            ),
        },
        {
            "role": "user",
            "content": f"Context:\n{context}\n\nQuestion: {question}",
        },
    ]

    try:
        # LiteLLM's Ollama provider expects raw Ollama base URL (no /v1 suffix).
        api_base = OLLAMA_BASE_URL
        resp = completion(
            model=_model_for_litellm(model_name),
            api_base=api_base,
            api_key="ollama",
            messages=messages,
            temperature=0.0,
            max_tokens=400,
        )
        answer = resp.choices[0].message.content if resp.choices else ""
        usage = getattr(resp, "usage", None) or {}
        usage_data = {
            "prompt_tokens": _usage_value(usage, "prompt_tokens"),
            "completion_tokens": _usage_value(usage, "completion_tokens"),
            "total_tokens": _usage_value(usage, "total_tokens"),
        }
        return str(answer), usage_data, "ok"
    except Exception as exc:
        return (
            f"Model call error: {exc}",
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "model_error",
        )


def _compute_ragas(rows: List[Dict[str, Any]], model_name: str) -> Tuple[List[Dict[str, float]], str]:
    if not all([evaluate, Dataset, llm_factory, faithfulness, context_precision, context_recall, answer_relevancy, OpenAI]):
        return [], "ragas_missing"

    try:
        payload = {
            "user_input": [r["question"] for r in rows],
            "response": [r["answer"] for r in rows],
            "retrieved_contexts": [[r["context"]] for r in rows],
            "reference": [r["ground_truth"] for r in rows],
        }
        ds = Dataset.from_dict(payload)

        ragas_model_name = _model_for_openai(model_name)
        openai_client = OpenAI(base_url=f"{OLLAMA_BASE_URL}/v1", api_key="ollama")
        ragas_llm = llm_factory(ragas_model_name, client=openai_client)

        # Use initialized metric objects expected by ragas evaluate().
        metric_objects = [
            copy.deepcopy(faithfulness),
            copy.deepcopy(context_precision),
            copy.deepcopy(context_recall),
            copy.deepcopy(answer_relevancy),
        ]

        ragas_embeddings = None
        answer_relevancy_enabled = False
        if embedding_factory:
            try:
                ragas_embeddings = embedding_factory(
                    provider="openai",
                    model=os.environ.get("RAG_EVAL_EMBED_MODEL", "nomic-embed-text"),
                    client=openai_client,
                )
                answer_relevancy_enabled = True
            except Exception:
                answer_relevancy_enabled = False
                # Remove answer_relevancy metric if no embeddings backend is available.
                metric_objects = [m for m in metric_objects if getattr(m, "name", "") != "answer_relevancy"]

        result = evaluate(
            ds,
            metrics=metric_objects,
            llm=ragas_llm,
            embeddings=ragas_embeddings,
            show_progress=False,
        )
        records = result.to_pandas().to_dict(orient="records")
        out = []
        for rec in records:
            if answer_relevancy_enabled:
                answer_rel = float(rec.get("answer_relevancy", 0.0) or 0.0)
            else:
                # Fallback when no embedding model is configured locally.
                answer_rel = float(
                    _overlap_score(str(rec.get("response", "")), str(rec.get("reference", "")))
                )

            out.append(
                {
                    "faithfulness": float(rec.get("faithfulness", 0.0) or 0.0),
                    "answer_relevancy": answer_rel,
                    "context_precision": float(rec.get("context_precision", 0.0) or 0.0),
                    "context_recall": float(rec.get("context_recall", 0.0) or 0.0),
                }
            )
        return out, "ok"
    except Exception as exc:
        app.logger.warning("RAGAS evaluation failed: %s", exc)
        return [], f"ragas_error: {type(exc).__name__}: {exc}"


def evaluate_metrics(model_name: str | None = None) -> Dict[str, Any]:
    selected_model = (model_name or MODEL_NAME).strip() or MODEL_NAME
    tool_outputs = _collect_tool_values()
    context = "\n\n".join([f"{name}:\n{text}" for name, text in tool_outputs.items()])

    rows: List[Dict[str, Any]] = []
    for item in EVAL_PROMPTS:
        answer, usage, model_status = _call_model(item["question"], context, selected_model)

        groundedness = _overlap_score(answer, context)
        # Tool-value score estimates answer grounding in tool outputs.
        # Higher means more answer content matches retrieved tool values.
        # Unlike groundedness (full context overlap), this isolates contribution
        # from tool-returned values only.
        tool_value = _safe_mean([_overlap_score(answer, txt) for txt in tool_outputs.values()])
        context_tokens = len(_norm_words(context))
        # Approximation proxy: lower context overlap implies more ungrounded content.
        hallucination_rate = 1.0 - groundedness

        rows.append(
            {
                "question": item["question"],
                "ground_truth": item["ground_truth"],
                "answer": answer,
                "context": context,
                "model_status": model_status,
                "prompt_tokens": usage["prompt_tokens"],
                "completion_tokens": usage["completion_tokens"],
                "total_tokens": usage["total_tokens"],
                "context_tokens": context_tokens,
                "groundedness": groundedness,
                "hallucination_rate": hallucination_rate,
                "tool_value_score": tool_value,
            }
        )

    ragas_scores, ragas_status = _compute_ragas(rows, selected_model)
    for idx, row in enumerate(rows):
        rs = ragas_scores[idx] if idx < len(ragas_scores) else {}
        row["faithfulness"] = float(rs.get("faithfulness", 0.0))
        row["answer_relevancy"] = float(rs.get("answer_relevancy", 0.0))
        row["context_precision"] = float(rs.get("context_precision", 0.0))
        row["context_recall"] = float(rs.get("context_recall", 0.0))

    summary = {
        "avg_hallucination_rate": _safe_mean([r["hallucination_rate"] for r in rows]),
        "avg_tool_value_score": _safe_mean([r["tool_value_score"] for r in rows]),
        "avg_faithfulness": _safe_mean([r["faithfulness"] for r in rows]),
        "avg_answer_relevancy": _safe_mean([r["answer_relevancy"] for r in rows]),
        "avg_context_precision": _safe_mean([r["context_precision"] for r in rows]),
        "avg_context_recall": _safe_mean([r["context_recall"] for r in rows]),
        "avg_prompt_tokens": _safe_mean([r["prompt_tokens"] for r in rows]),
        "avg_completion_tokens": _safe_mean([r["completion_tokens"] for r in rows]),
        "avg_context_tokens": _safe_mean([r["context_tokens"] for r in rows]),
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": selected_model,
        "ollama_base_url": OLLAMA_BASE_URL,
        "ragas_status": ragas_status,
        "rows": rows,
        "summary": summary,
        "tool_outputs": tool_outputs,
    }


def get_cached_metrics(model_name: str | None = None, force_refresh: bool = False) -> Dict[str, Any]:
    selected_model = (model_name or MODEL_NAME).strip() or MODEL_NAME
    cache_key = selected_model.lower()
    now_ts = datetime.now(timezone.utc).timestamp()
    cache_entry = _METRICS_CACHE.get(cache_key, {"generated_at_ts": 0.0, "data": None})
    cached = cache_entry.get("data")
    generated_at_ts = float(cache_entry.get("generated_at_ts", 0.0))

    if (not force_refresh) and cached is not None and (now_ts - generated_at_ts) < CACHE_TTL_SECONDS:
        return cached

    fresh = evaluate_metrics(selected_model)
    _METRICS_CACHE[cache_key] = {"data": fresh, "generated_at_ts": now_ts}
    return fresh


def _quality_chart(data: Dict[str, Any]) -> bytes:
    summary = data["summary"]
    labels = [
        "Non-Hallucination",
        "Tool Value",
        "Faithfulness",
        "Answer Relevancy",
        "Context Precision",
        "Context Recall",
    ]
    values = [
        1.0 - summary["avg_hallucination_rate"],
        summary["avg_tool_value_score"],
        summary["avg_faithfulness"],
        summary["avg_answer_relevancy"],
        summary["avg_context_precision"],
        summary["avg_context_recall"],
    ]

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(labels, values, color=["#2E86AB", "#A23B72", "#F18F01", "#C73E1D", "#4CAF50", "#6A4C93"])
    ax.set_ylim(0, 1)
    ax.set_ylabel("Score")
    ax.set_title("RAG Quality Metrics (RAGAS + standard)")
    ax.tick_params(axis="x", labelrotation=20)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def _token_chart(data: Dict[str, Any]) -> bytes:
    rows = data["rows"]
    prompts = [f"P{i+1}" for i in range(len(rows))]
    prompt_tokens = [r["prompt_tokens"] for r in rows]
    completion_tokens = [r["completion_tokens"] for r in rows]
    context_tokens = [r["context_tokens"] for r in rows]

    x = range(len(prompts))
    width = 0.25

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar([i - width for i in x], prompt_tokens, width, label="Prompt Tokens", color="#2E86AB")
    ax.bar(x, completion_tokens, width, label="Completion Tokens", color="#F18F01")
    ax.bar([i + width for i in x], context_tokens, width, label="Available Context Tokens", color="#4CAF50")
    ax.set_xticks(list(x))
    ax.set_xticklabels(prompts)
    ax.set_ylabel("Tokens")
    ax.set_title("Token Usage per Prompt vs Available Context")
    ax.legend()
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


@app.route("/")
def index() -> str:
    return (
        "<html><head><title>RAG Metrics</title></head><body style='font-family:Arial,sans-serif;'>"
        "<h1>RAG Evaluation Metrics Dashboard</h1>"
        "<p>Generated with <b>RAGAS</b>, <b>litellm</b>, and standard RAG metrics.</p>"
        "<p>Includes tool-value contribution and token usage across 5 standard prompts.</p>"
        "<img src='/metrics/quality.png' alt='quality chart' style='max-width:100%;'><br><br>"
        "<img src='/metrics/tokens.png' alt='token chart' style='max-width:100%;'><br><br>"
        "<p><a href='/metrics.json'>View raw metrics JSON</a></p>"
        "</body></html>"
    )


@app.route("/metrics.json")
def metrics_json() -> Response:
    model_name = request.args.get("model", MODEL_NAME)
    force_refresh = request.args.get("refresh", "false").lower() == "true"
    return jsonify(get_cached_metrics(model_name, force_refresh=force_refresh))


@app.route("/metrics/quality.png")
def metrics_quality_chart() -> Response:
    model_name = request.args.get("model", MODEL_NAME)
    force_refresh = request.args.get("refresh", "false").lower() == "true"
    image = _quality_chart(get_cached_metrics(model_name, force_refresh=force_refresh))
    return Response(image, mimetype="image/png")


@app.route("/metrics/tokens.png")
def metrics_token_chart() -> Response:
    model_name = request.args.get("model", MODEL_NAME)
    force_refresh = request.args.get("refresh", "false").lower() == "true"
    image = _token_chart(get_cached_metrics(model_name, force_refresh=force_refresh))
    return Response(image, mimetype="image/png")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=9071, debug=False)
