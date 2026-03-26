"""RAG evaluation metrics dashboard on http://localhost:9071."""

import io
import os
import re
from datetime import datetime, timezone
from statistics import mean
from typing import Any, Dict, List, Tuple

from flask import Flask, Response, jsonify

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    from litellm import completion
except Exception:  # pragma: no cover - dependency may be missing locally
    completion = None

try:
    from ragas import evaluate
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics.collections import answer_relevancy, context_precision, context_recall, faithfulness
    from datasets import Dataset
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - dependency may be missing locally
    evaluate = None
    LangchainLLMWrapper = None
    answer_relevancy = None
    context_precision = None
    context_recall = None
    faithfulness = None
    Dataset = None
    ChatOpenAI = None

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

EVAL_PROMPTS = [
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

_METRICS_CACHE: Dict[str, Any] = {"generated_at_ts": 0.0, "data": None}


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
    sensor = Sensor(dataset)
    npk_data = load_npk_composition(NPK_DATA_PATH)

    outputs: Dict[str, str] = {}
    try:
        outputs["GetWeatherInfo"] = get_weather_info_from_sensor(sensor)
    except Exception as exc:
        outputs["GetWeatherInfo"] = f"Tool error: {exc}"

    try:
        outputs["GetFertilizerRecommendation"] = get_fertilizer_recommendation_from_data(
            sensor, dataset, npk_data
        )
    except Exception as exc:
        outputs["GetFertilizerRecommendation"] = f"Tool error: {exc}"

    try:
        reading = sensor.get_reading()
        crop_type = reading.get("crop_type", "unknown")
        temperature = float(reading.get("temperature", 0.0) or 0.0)
        humidity = float(reading.get("humidity", 0.0) or 0.0)
        moisture = float(reading.get("moisture", 0.0) or 0.0)
        outputs["GetApplicationSchedule"] = f"""Fertilizer Application Schedule (Next 7 Days):
• Crop: {crop_type}
• Temperature: {temperature:.1f}°C
• Humidity: {humidity:.1f}%
• Soil Moisture: {moisture:.1f}%
• Best Time: Early morning (6-8 AM) or Late evening (4-6 PM)
• Precautions: Avoid heavy rain, apply during cool hours, maintain waterbody buffer."""
    except Exception as exc:
        outputs["GetApplicationSchedule"] = f"Tool error: {exc}"

    outputs["GetEnvironmentalImpactInfo"] = (
        "Maintain 10m buffer from water bodies, avoid over-application, "
        "prevent nutrient runoff, and prefer sustainable application timing."
    )
    return outputs


def _call_model(question: str, context: str) -> Tuple[str, Dict[str, int], str]:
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
        resp = completion(
            model=MODEL_NAME,
            api_base=f"{OLLAMA_BASE_URL}/v1",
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


def _compute_ragas(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, float]], str]:
    if not all([evaluate, Dataset, answer_relevancy, context_precision, context_recall, faithfulness]):
        return [], "ragas_missing"

    try:
        payload = {
            "question": [r["question"] for r in rows],
            "answer": [r["answer"] for r in rows],
            "contexts": [[r["context"]] for r in rows],
            "ground_truth": [r["ground_truth"] for r in rows],
        }
        ds = Dataset.from_dict(payload)

        llm = None
        if ChatOpenAI and LangchainLLMWrapper:
            llm = LangchainLLMWrapper(
                ChatOpenAI(
                    base_url=f"{OLLAMA_BASE_URL}/v1",
                    api_key="ollama",
                    model=MODEL_NAME.removeprefix("ollama/"),
                    temperature=0.0,
                )
            )

        result = evaluate(
            ds,
            metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
            llm=llm,
        )
        records = result.to_pandas().to_dict(orient="records")
        out = []
        for rec in records:
            out.append(
                {
                    "faithfulness": float(rec.get("faithfulness", 0.0) or 0.0),
                    "answer_relevancy": float(rec.get("answer_relevancy", 0.0) or 0.0),
                    "context_precision": float(rec.get("context_precision", 0.0) or 0.0),
                    "context_recall": float(rec.get("context_recall", 0.0) or 0.0),
                }
            )
        return out, "ok"
    except Exception as exc:
        app.logger.warning("RAGAS evaluation failed: %s", exc)
        return [], "ragas_error"


def evaluate_metrics() -> Dict[str, Any]:
    tool_outputs = _collect_tool_values()
    context = "\n\n".join([f"{name}:\n{text}" for name, text in tool_outputs.items()])

    rows: List[Dict[str, Any]] = []
    for item in EVAL_PROMPTS:
        answer, usage, model_status = _call_model(item["question"], context)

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

    ragas_scores, ragas_status = _compute_ragas(rows)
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
        "model": MODEL_NAME,
        "ollama_base_url": OLLAMA_BASE_URL,
        "ragas_status": ragas_status,
        "rows": rows,
        "summary": summary,
        "tool_outputs": tool_outputs,
    }


def get_cached_metrics() -> Dict[str, Any]:
    now_ts = datetime.now(timezone.utc).timestamp()
    cached = _METRICS_CACHE.get("data")
    generated_at_ts = float(_METRICS_CACHE.get("generated_at_ts", 0.0))

    if cached is not None and (now_ts - generated_at_ts) < CACHE_TTL_SECONDS:
        return cached

    fresh = evaluate_metrics()
    _METRICS_CACHE["data"] = fresh
    _METRICS_CACHE["generated_at_ts"] = now_ts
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
    return jsonify(get_cached_metrics())


@app.route("/metrics/quality.png")
def metrics_quality_chart() -> Response:
    image = _quality_chart(get_cached_metrics())
    return Response(image, mimetype="image/png")


@app.route("/metrics/tokens.png")
def metrics_token_chart() -> Response:
    image = _token_chart(get_cached_metrics())
    return Response(image, mimetype="image/png")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=9071, debug=False)
