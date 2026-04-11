from flask import Blueprint, request, jsonify, render_template, send_file
from datetime import datetime, timezone, timedelta
import csv
import os
import io
import logging
import json
import re
import numpy as np

logger = logging.getLogger(__name__)

# pdf generation imports
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer,
    PageBreak,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

from backend.utils.calculator import bayesian_survival
from backend.utils.gemini_helper import generate_recommendations
from backend.models.ml_model import ml_model

disease_bp = Blueprint("disease", __name__)


def get_project_root():
    """Helper function to get the project root directory"""
    # Go up from backend/routes/ to project root
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_diseases():
    """Helper function to load diseases from CSV"""
    csv_path = os.path.join(get_project_root(), "hospital_data.csv")
    diseases = []
    try:
        with open(csv_path, newline="", encoding="utf-8") as csvfile:
            reader = csv.DictReader(csvfile)
            diseases = [row["Disease"] for row in reader]
        print(f"Loaded {len(diseases)} diseases from CSV")
    except FileNotFoundError:
        print(f"Error: hospital_data.csv not found at {csv_path}")
    except Exception as e:
        print(f"Error loading diseases: {e}")
    return diseases


def _load_hospital_hints():
    """Load disease presets from hospital_data.csv for smarter report intake suggestions."""
    csv_path = os.path.join(get_project_root(), "hospital_data.csv")
    hints = []
    try:
        with open(csv_path, newline="", encoding="utf-8") as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                try:
                    hints.append(
                        {
                            "disease": row.get("Disease", "").strip(),
                            "prevalence": float(row.get("Prevalence", 0) or 0),
                            "sensitivity": float(row.get("Sensitivity", 0) or 0),
                            "false_positive": float(row.get("FalsePositive", 0) or 0),
                        }
                    )
                except (TypeError, ValueError):
                    continue
    except FileNotFoundError:
        logger.warning("hospital_data.csv not found at %s", csv_path)
    except Exception as e:
        logger.warning("Could not load hospital data hints: %s", e)
    return hints


def _rank_hospital_presets(text, metrics):
    """Rank CSV disease presets using extracted keywords and basic lab patterns."""
    normalized = (text or "").lower()
    hints = _load_hospital_hints()
    ranked = []

    temperature_c = metrics.get("temperature_c")
    glucose = metrics.get("glucose")
    systolic_bp = metrics.get("systolic_bp")
    diastolic_bp = metrics.get("diastolic_bp")

    for item in hints:
        disease = item["disease"]
        disease_lower = disease.lower()
        score = 0.0
        reasons = []

        if disease_lower and disease_lower in normalized:
            score += 5
            reasons.append("disease name matched report text")

        tokens = [token for token in re.split(r"\s+", disease_lower) if len(token) > 2]
        token_hits = sum(1 for token in tokens if token in normalized)
        if token_hits:
            score += token_hits * 1.5
            reasons.append(f"{token_hits} disease term(s) matched")

        if glucose is not None:
            if glucose >= 126 and "diabetes" in disease_lower:
                score += 4
                reasons.append("elevated glucose supports diabetes profile")
            if glucose >= 140 and "gestational diabetes" in disease_lower:
                score += 3
                reasons.append("elevated glucose supports gestational diabetes profile")

        if systolic_bp is not None and diastolic_bp is not None:
            if systolic_bp >= 140 or diastolic_bp >= 90:
                if "hypertension" in disease_lower:
                    score += 4
                    reasons.append("high blood pressure matches hypertension")
                if "heart disease" in disease_lower or "myocardial infarction" in disease_lower:
                    score += 2.5
                    reasons.append("blood pressure pattern may indicate cardiovascular risk")
                if "stroke" in disease_lower:
                    score += 2
                    reasons.append("blood pressure pattern may indicate stroke risk")

        if temperature_c is not None and temperature_c >= 38:
            if any(keyword in disease_lower for keyword in ["influenza", "covid", "pneumonia", "tuberculosis", "sepsis", "meningitis", "encephalitis"]):
                score += 2.5
                reasons.append("fever pattern matches infection profile")

        if any(keyword in normalized for keyword in ["chest pain", "shortness of breath", "breathlessness"]):
            if any(keyword in disease_lower for keyword in ["heart disease", "myocardial infarction", "pulmonary embolism", "heart failure", "pneumonia"]):
                score += 2.5
                reasons.append("cardiopulmonary symptoms align with the condition")

        if any(keyword in normalized for keyword in ["cough", "fever", "breathing", "sore throat"]):
            if any(keyword in disease_lower for keyword in ["influenza", "covid", "pneumonia", "tuberculosis", "asthma", "copd"]):
                score += 1.5
                reasons.append("respiratory symptoms align with the condition")

        if any(keyword in normalized for keyword in ["rash", "itching", "skin", "lesion", "mole"]):
            if any(keyword in disease_lower for keyword in ["psoriasis", "lupus", "shingles", "herpes", "chickenpox", "melanoma", "eczema"]):
                score += 1.5
                reasons.append("skin findings align with dermatology profile")

        ranked.append(
            {
                **item,
                "score": round(score, 2),
                "reasons": reasons[:3],
            }
        )

    ranked.sort(key=lambda row: row["score"], reverse=True)
    return ranked[:5]


def _analyze_uploaded_image(uploaded_file, model_type="eyes"):
    """Best-effort image analysis using the existing disease-image models."""
    if not uploaded_file:
        return None

    try:
        from backend.routes.predict_disease_type_routes import (
            MODEL_CONFIG,
            TF_AVAILABLE,
            preprocess_image,
            run_keras_inference,
            run_tflite_inference,
        )
    except Exception as e:
        return {"success": False, "error": f"Image analysis module unavailable: {e}"}

    if not TF_AVAILABLE:
        return {
            "success": False,
            "supported": False,
            "error": "Image disease prediction is unavailable in this environment.",
        }

    model_type = (model_type or "eyes").lower()
    if model_type not in MODEL_CONFIG:
        return {"success": False, "error": f"Invalid image type '{model_type}'."}

    try:
        img_array = preprocess_image(uploaded_file, model_type)
        if MODEL_CONFIG[model_type]["format"] == "keras":
            preds = run_keras_inference(model_type, img_array)
        else:
            preds = run_tflite_inference(model_type, img_array)

        idx = int(np.argmax(preds))
        confidence = float(preds[idx])

        return {
            "success": True,
            "type": model_type,
            "prediction": MODEL_CONFIG[model_type]["class_names"][idx],
            "confidence": round(confidence * 100, 2),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def _build_decision_trail(report_analysis, metrics, hospital_presets, triage_payload, image_result=None):
    """Create a short explainability trail for judge-facing UI output."""
    trail = []

    suggested = (report_analysis or {}).get("suggested_disease")
    matched_names = (report_analysis or {}).get("matched_symptom_names") or []

    if suggested:
        trail.append(f"Text signals point toward {suggested}.")
    if matched_names:
        trail.append(f"Matched symptoms: {', '.join(matched_names[:4])}.")

    if metrics:
        metric_bits = []
        if metrics.get("age"):
            metric_bits.append(f"age {metrics['age']}")
        if metrics.get("glucose") is not None:
            metric_bits.append(f"glucose {metrics['glucose']}")
        if metrics.get("temperature_c") is not None:
            metric_bits.append(f"temperature {metrics['temperature_c']} C")
        if metrics.get("systolic_bp") and metrics.get("diastolic_bp"):
            metric_bits.append(f"BP {metrics['systolic_bp']}/{metrics['diastolic_bp']}")
        if metric_bits:
            trail.append(f"Extracted metrics: {', '.join(metric_bits)}.")

    if hospital_presets:
        best = hospital_presets[0]
        trail.append(
            f"Top hospital preset: {best['disease']} scored {best['score']:.1f}."
        )

    if image_result and image_result.get("success"):
        trail.append(
            f"Image model suggests {image_result['prediction']} at {image_result['confidence']}% confidence."
        )

    if triage_payload:
        trail.append(f"Triage guardrail classifies the case as {triage_payload['level_text']}.")

    return trail[:5]


def _read_uploaded_report_text(uploaded_file):
    """Best-effort text extraction from report uploads for rapid hackathon intake."""
    if not uploaded_file:
        return ""

    filename = (uploaded_file.filename or "").lower()
    ext = os.path.splitext(filename)[1]

    try:
        if ext in {".txt", ".csv", ".json", ".md", ".log"}:
            return uploaded_file.read().decode("utf-8", errors="ignore")

        if ext == ".pdf":
            try:
                from pypdf import PdfReader

                reader = PdfReader(io.BytesIO(uploaded_file.read()))
                text_chunks = [(page.extract_text() or "") for page in reader.pages]
                return "\n".join(text_chunks)
            except Exception:
                return ""

        if ext in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
            try:
                from PIL import Image
                import pytesseract

                image = Image.open(uploaded_file.stream)
                return pytesseract.image_to_string(image)
            except Exception:
                return ""
    except Exception:
        return ""

    return ""


def _extract_float(text, patterns, default=None):
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            try:
                return float(match.group(1))
            except (TypeError, ValueError):
                continue
    return default


def _extract_report_metrics(text):
    """Extract common measurable signals from free text using lightweight regex parsing."""
    age = _extract_float(
        text,
        [r"\bage\s*[:=]?\s*(\d{1,3})\b", r"\b(\d{1,3})\s*(?:years|yrs)\s*old\b"],
    )
    glucose = _extract_float(
        text,
        [r"\bglucose\s*[:=]?\s*(\d+(?:\.\d+)?)", r"\bfbs\s*[:=]?\s*(\d+(?:\.\d+)?)"],
    )
    temp_c = _extract_float(
        text,
        [r"\btemp(?:erature)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*[Cc]\b"],
    )

    bp_match = re.search(r"\bbp\s*[:=]?\s*(\d{2,3})\s*/\s*(\d{2,3})", text, flags=re.IGNORECASE)
    systolic_bp = int(bp_match.group(1)) if bp_match else None
    diastolic_bp = int(bp_match.group(2)) if bp_match else None

    return {
        "age": int(age) if age and 0 < age < 130 else None,
        "glucose": glucose,
        "temperature_c": temp_c,
        "systolic_bp": systolic_bp,
        "diastolic_bp": diastolic_bp,
    }


def _analyze_report_text(text):
    """Infer disease and symptom hints from report text to reduce manual data entry."""
    normalized = (text or "").lower()
    if not normalized.strip():
        return {
            "suggested_disease": None,
            "matched_symptom_keys": [],
            "matched_symptom_names": [],
            "disease_scores": [],
        }

    disease_scores = []
    best_disease_key = None
    best_score = 0
    best_matched = {}

    for disease_key in ml_model.get_available_diseases():
        try:
            symptoms = ml_model.get_disease_symptoms(disease_key)
        except Exception:
            continue

        score = 0
        matched = {}
        disease_label = disease_key.replace("_", " ")
        if disease_label in normalized:
            score += 2

        for symptom_key, symptom_name in symptoms.items():
            symptom_token = symptom_key.replace("_", " ")
            if symptom_token in normalized or symptom_name.lower() in normalized:
                score += 1
                matched[symptom_key] = symptom_name

        disease_scores.append({
            "disease": disease_key.replace("_", " ").title(),
            "score": score,
        })

        if score > best_score:
            best_score = score
            best_disease_key = disease_key
            best_matched = matched

    disease_scores.sort(key=lambda item: item["score"], reverse=True)

    return {
        "suggested_disease": best_disease_key.replace("_", " ").title() if best_disease_key and best_score > 0 else None,
        "matched_symptom_keys": list(best_matched.keys())[:10],
        "matched_symptom_names": list(best_matched.values())[:10],
        "disease_scores": disease_scores[:5],
    }


def _triage_assessment(symptoms, posterior_probability=None):
    normalized = {str(item).strip().lower() for item in (symptoms or [])}
    normalized = {item.replace("_", " ") for item in normalized}

    rules = [
        {
            "all": {"chest pain", "shortness of breath"},
            "level": "emergency",
            "title": "Possible cardiopulmonary emergency",
            "message": "Chest pain with breathlessness needs urgent in-person evaluation.",
        },
        {
            "all": {"high fever", "confusion"},
            "level": "emergency",
            "title": "Possible severe infection",
            "message": "High fever with confusion is a high-risk red flag.",
        },
        {
            "all": {"persistent vomiting", "dehydration"},
            "level": "urgent",
            "title": "Fluid loss risk",
            "message": "Persistent vomiting and dehydration can worsen rapidly.",
        },
        {
            "all": {"headache", "vision problems"},
            "level": "urgent",
            "title": "Neurological warning pattern",
            "message": "Headache plus visual disturbance should be reviewed soon.",
        },
    ]

    alerts = []
    for rule in rules:
        if rule["all"].issubset(normalized):
            alerts.append(
                {
                    "level": rule["level"],
                    "title": rule["title"],
                    "message": rule["message"],
                }
            )

    probability = posterior_probability if isinstance(posterior_probability, (int, float)) else None
    if probability is not None and probability >= 0.85:
        alerts.append(
            {
                "level": "urgent",
                "title": "High predicted risk",
                "message": "Model posterior probability is high. Consider clinician follow-up today.",
            }
        )

    if any(alert["level"] == "emergency" for alert in alerts):
        level = "emergency"
    elif any(alert["level"] == "urgent" for alert in alerts):
        level = "urgent"
    else:
        level = "routine"

    level_text = {
        "emergency": "Emergency",
        "urgent": "Urgent",
        "routine": "Routine",
    }

    next_steps = {
        "emergency": [
            "Seek emergency care now.",
            "Do not rely only on this tool for decision making.",
            "Carry your test reports and symptom timeline.",
        ],
        "urgent": [
            "Book a clinician consultation within 24 hours.",
            "Monitor worsening symptoms every 4-6 hours.",
            "Keep hydration and medication logs ready.",
        ],
        "routine": [
            "Continue symptom monitoring for 48-72 hours.",
            "Follow preventive care and hydration guidance.",
            "Re-run prediction if new symptoms appear.",
        ],
    }

    return {
        "level": level,
        "level_text": level_text[level],
        "alerts": alerts,
        "next_steps": next_steps[level],
    }


def _default_followup_plan(disease, risk_level, symptoms, posterior_probability, age=None, image_result=None):
    disease_name = disease or "current condition"
    probability_percent = round((posterior_probability or 0) * 100, 1)
    symptom_text = ", ".join([str(item).replace("_", " ") for item in (symptoms or [])[:3]])
    age_text = f" Age {age}." if age else ""
    image_text = ""
    if image_result and image_result.get("success"):
        image_text = f" Image input suggests {image_result['prediction']}."
    summary = (
        f"For {disease_name}, current risk is marked as {risk_level}. "
        f"Posterior probability is {probability_percent}%. "
        f"Use this plan for monitoring and escalation readiness.{age_text}{image_text}"
    )

    if symptom_text:
        summary += f" Key symptoms noted: {symptom_text}."

    risk_key = str(risk_level or "").lower()
    if risk_key in {"high", "critical", "urgent"}:
        tasks = [
            {
                "day": 1,
                "title": "Day 1 escalation check",
                "details": "Review symptoms, vitals, and any red flags with a clinician or caregiver.",
            },
            {
                "day": 2,
                "title": "Day 2 monitoring",
                "details": "Track symptom changes, medication timing, and hydration every few hours.",
            },
            {
                "day": 3,
                "title": "Day 3 escalation gate",
                "details": "If there is no improvement, seek in-person medical review immediately.",
            },
        ]
    else:
        tasks = [
            {
                "day": 1,
                "title": "Day 1 check-in",
                "details": "Track symptom intensity, hydration, and temperature.",
            },
            {
                "day": 2,
                "title": "Day 2 review",
                "details": "Compare symptom trend and verify medication adherence.",
            },
            {
                "day": 3,
                "title": "Day 3 escalation gate",
                "details": "If symptoms worsen or red flags appear, seek clinician evaluation.",
            },
        ]

    return {
        "summary": summary,
        "tasks": tasks,
        "generated_by": "rule-engine",
    }


@disease_bp.route("/api/ai/case-intake", methods=["POST"])
def ai_case_intake():
    """Multimodal intake: report text/file plus optional image analysis and explainability trail."""
    report_text = (request.form.get("report_text") or "").strip()
    uploaded_report = request.files.get("report")
    uploaded_image = request.files.get("image")
    image_type = (request.form.get("image_type") or request.form.get("model_type") or "eyes").strip().lower()

    extracted_report_text = _read_uploaded_report_text(uploaded_report)
    combined_text = "\n".join(part for part in [report_text, extracted_report_text] if part).strip()

    if not combined_text and not uploaded_image:
        return jsonify({"success": False, "error": "Provide report text, a report file, or an image."}), 400

    metrics = _extract_report_metrics(combined_text) if combined_text else {}
    report_analysis = _analyze_report_text(combined_text) if combined_text else {
        "suggested_disease": None,
        "matched_symptom_keys": [],
        "matched_symptom_names": [],
        "disease_scores": [],
    }
    hospital_presets = _rank_hospital_presets(combined_text, metrics) if combined_text else []
    triage_preview = _triage_assessment(report_analysis.get("matched_symptom_keys", []), None)
    image_result = _analyze_uploaded_image(uploaded_image, image_type) if uploaded_image else None

    trail = _build_decision_trail(report_analysis, metrics, hospital_presets, triage_preview, image_result)
    overall_risk = triage_preview.get("level_text", "Routine")
    if image_result and image_result.get("success") and image_result.get("confidence", 0) >= 80:
        trail.insert(0, f"Image confidence is high for {image_result['prediction']}.")

    return jsonify(
        {
            "success": True,
            "text_preview": combined_text[:800],
            "extracted_metrics": metrics,
            "report_analysis": report_analysis,
            "hospital_presets": hospital_presets,
            "top_hospital_preset": hospital_presets[0] if hospital_presets else None,
            "triage_preview": triage_preview,
            "image_analysis": image_result,
            "decision_trail": trail,
            "summary": {
                "risk_level": overall_risk,
                "recommended_next_step": (
                    "Emergency care now" if overall_risk == "Emergency" else
                    "Clinician follow-up today" if overall_risk == "Urgent" else
                    "Continue monitoring and apply suggestions"
                ),
            },
        }
    ), 200


@disease_bp.route("/api/ai/report-intake", methods=["POST"])
def ai_report_intake():
    """Feature 1: Parse uploaded text/image reports and suggest disease inputs."""
    report_text = (request.form.get("report_text") or "").strip()
    uploaded_file = request.files.get("report")

    extracted_file_text = _read_uploaded_report_text(uploaded_file)
    combined_text = "\n".join(part for part in [report_text, extracted_file_text] if part).strip()

    if not combined_text:
        return jsonify({"success": False, "error": "Provide report text or upload a supported file."}), 400

    metrics = _extract_report_metrics(combined_text)
    analysis = _analyze_report_text(combined_text)
    hospital_presets = _rank_hospital_presets(combined_text, metrics)
    triage_payload = _triage_assessment(analysis.get("matched_symptom_keys", []), None)

    return jsonify(
        {
            "success": True,
            "text_preview": combined_text[:800],
            "extracted_metrics": metrics,
            "suggestions": analysis,
            "hospital_presets": hospital_presets,
            "top_hospital_preset": hospital_presets[0] if hospital_presets else None,
            "triage_preview": triage_payload,
        }
    ), 200


@disease_bp.route("/api/ai/triage", methods=["POST"])
def ai_triage():
    """Feature 2: Rule-based emergency triage guardrail."""
    data = request.get_json(silent=True) or {}
    symptoms = data.get("symptoms", [])
    posterior_probability = data.get("posterior_probability")

    try:
        if posterior_probability is not None:
            posterior_probability = float(posterior_probability)
    except (TypeError, ValueError):
        posterior_probability = None

    result = _triage_assessment(symptoms, posterior_probability)
    return jsonify({"success": True, **result}), 200


@disease_bp.route("/api/ai/followup-plan", methods=["POST"])
def ai_followup_plan():
    """Feature 3: Generate personalized 3-day follow-up plan with optional AI text."""
    data = request.get_json(silent=True) or {}
    disease = data.get("disease")
    risk_level = data.get("risk_level", "Moderate")
    symptoms = data.get("symptoms", [])
    language = data.get("language", "english")
    age = data.get("age")
    image_result = data.get("image_result")

    try:
        posterior_probability = float(data.get("posterior_probability", 0) or 0)
    except (TypeError, ValueError):
        posterior_probability = 0

    plan = _default_followup_plan(disease, risk_level, symptoms, posterior_probability, age=age, image_result=image_result)

    try:
        ai_result = generate_recommendations(
            disease_name=disease,
            prior_probability=max(0.0, posterior_probability - 0.15),
            posterior_probability=max(0.0, min(1.0, posterior_probability)),
            test_result="positive" if posterior_probability >= 0.5 else "negative",
            language=language,
        )
        if ai_result.get("success"):
            plan["summary"] = ai_result.get("recommendations", plan["summary"])
            plan["generated_by"] = "gemini"
    except Exception:
        pass

    created_at = datetime.now(timezone.utc)
    scheduled = []
    for task in plan["tasks"]:
        scheduled.append(
            {
                **task,
                "due_at": (created_at + timedelta(days=int(task["day"]))).isoformat(),
                "status": "pending",
            }
        )

    return (
        jsonify(
            {
                "success": True,
                "created_at": created_at.isoformat(),
                "plan_summary": plan["summary"],
                "generated_by": plan["generated_by"],
                "tasks": scheduled,
            }
        ),
        200,
    )


@disease_bp.route("/")
def home():
    """Render the home page with ML Prediction"""
    # diseases = load_diseases() # OLD: Loaded from CSV
    # NEW: Load only diseases supported by the ML model
    ml_diseases = ml_model.get_available_diseases()
    diseases = [d.replace("_", " ").title() for d in ml_diseases]
    return render_template("home.html", diseases=diseases)


@disease_bp.route("/calculator")
def calculator():
    """Render the calculator page (Bayesian calculator)"""
    diseases = load_diseases()
    return render_template("calculator.html", diseases=diseases)


@disease_bp.route("/preset", methods=["POST"])
def preset():
    """Handle preset disease selection"""
    disease_name = request.json.get("disease")

    if not disease_name:
        return jsonify({"error": "Disease name is required"}), 400

    try:
        csv_path = os.path.join(get_project_root(), "hospital_data.csv")

        with open(csv_path, newline="", encoding="utf-8") as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                if row["Disease"].lower() == disease_name.lower():
                    p_d = float(row["Prevalence"])
                    sensitivity = float(row["Sensitivity"])
                    false_pos = float(row["FalsePositive"])

                    # Bayes' Theorem calculation (using utility)
                    try:
                        p_d_given_pos = bayesian_survival(p_d, sensitivity, false_pos)
                    except ValueError as e:
                        return jsonify({"error": str(e)}), 400

                    return jsonify(
                        {
                            "p_d_given_pos": round(p_d_given_pos, 4),
                            "prior": p_d,
                            "sensitivity": sensitivity,
                            "falsePositive": false_pos,
                        }
                    )

        return jsonify({"error": "Disease not found"}), 404

    except FileNotFoundError:
        return jsonify({"error": "Hospital data file not found"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@disease_bp.route("/disease", methods=["POST"])
def disease():
    """Calculate disease probability based on test results"""
    data = request.json
    try:
        # Input extraction
        p_d = float(data.get("pD"))
        sensitivity = float(data.get("sensitivity"))
        false_pos = float(data.get("falsePositive"))
        test_result = data.get("testResult", "positive").lower()

        # Input validation
        for name, value in [
            ("Prevalence", p_d),
            ("Sensitivity", sensitivity),
            ("FalsePositive", false_pos),
        ]:
            if not (0.0 <= value <= 1.0):
                raise ValueError(
                    f"{name} must be between 0 and 1 (inclusive). Got {value}."
                )

        if test_result not in {"positive", "negative"}:
            raise ValueError('testResult must be either "positive" or "negative".')

        specificity = 1 - false_pos

        # Bayes' Theorem calculation for both positive and negative results
        if test_result == "positive":
            numerator = sensitivity * p_d
            denominator = numerator + (1 - specificity) * (1 - p_d)
        else:  # negative
            numerator = (1 - sensitivity) * p_d
            denominator = numerator + specificity * (1 - p_d)

        if denominator == 0:
            return (
                jsonify(
                    {
                        "error": "Calculation error: Division by zero. Please check your input values."
                    }
                ),
                400,
            )

        p_d_given_result = numerator / denominator

        return jsonify(
            {"p_d_given_result": round(p_d_given_result, 4), "test_result": test_result}
        )

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {str(e)}"}), 500


@disease_bp.route("/contact")
def contact():
    """Render the Contact page"""
    return render_template("contact.html")


@disease_bp.route("/gemini-recommendations", methods=["POST"])
def gemini_recommendations():
    """
    Generate AI-powered recommendations using Gemini API based on the calculation results.
    """
    data = request.json
    try:
        disease_name = data.get("disease_name")  # Optional, can be None
        prior_probability = float(data.get("prior_probability"))
        posterior_probability = float(data.get("posterior_probability"))
        test_result = data.get("test_result", "positive")
        language = data.get("language", "english")  # Default to English

        # Call Gemini API
        result = generate_recommendations(
            disease_name=disease_name,
            prior_probability=prior_probability,
            posterior_probability=posterior_probability,
            test_result=test_result,
            language=language,
        )

        return jsonify(result)

    except ValueError as e:
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Invalid input: {str(e)}",
                    "recommendations": "Unable to generate recommendations. Please check your inputs.",
                }
            ),
            400,
        )
    except Exception as e:
        return (
            jsonify(
                {
                    "success": False,
                    "error": str(e),
                    "recommendations": "Unable to generate recommendations. Please try again later.",
                }
            ),
            500,
        )


# PDF generation route
@disease_bp.route("/download-results", methods=["POST"])
def download_results():
    """Download calculation results as PDF only"""
    data = request.json

    try:
        # Extract calculation data
        prior = float(data.get("prior_probability", 0))
        posterior = float(data.get("posterior_probability", 0))
        disease_name = data.get("disease_name", "Custom Disease")
        test_result = str(data.get("test_result", "positive")).capitalize()
        sensitivity = float(data.get("sensitivity", 0))
        false_positive = float(data.get("false_positive", 0))

        # Create PDF
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=letter, topMargin=0.5 * inch, bottomMargin=0.5 * inch
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "TitleStyle",
            parent=styles["Heading1"],
            fontSize=24,
            textColor=colors.HexColor("#1f77b4"),
            alignment=1,
            spaceAfter=20,
        )

        story = []

        # Title
        story.append(Paragraph("Possibility Report", title_style))
        story.append(Spacer(1, 0.3 * inch))

        # Timestamp
        story.append(
            Paragraph(
                f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 0.2 * inch))

        # Results table
        table_data = [
            ["Parameter", "Value"],
            ["Disease Name", disease_name],
            ["Prior Probability", f"{prior:.4f}"],
            ["Posterior Probability", f"{posterior:.4f}"],
            ["Test Result", test_result],
            ["Sensitivity", f"{sensitivity:.4f}"],
            ["False Positive Rate", f"{false_positive:.4f}"],
        ]

        table = Table(table_data, colWidths=[3 * inch, 3 * inch])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f77b4")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 1, colors.black),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.lightgrey],
                    ),
                ]
            )
        )

        story.append(table)
        story.append(Spacer(1, 0.3 * inch))

        # Risk assessment
        risk_level = (
            "High Risk"
            if posterior > 0.7
            else "Moderate Risk" if posterior > 0.3 else "Low Risk"
        )

        story.append(
            Paragraph(f"<b>Risk Assessment:</b> {risk_level}", styles["Normal"])
        )
        story.append(Spacer(1, 0.2 * inch))

        # Disclaimer
        story.append(
            Paragraph(
                "<i>This report is for educational purposes only. "
                "Consult healthcare professionals for medical advice.</i>",
                styles["Normal"],
            )
        )
        doc.title = "Possibility Report"
        doc.build(story)  #  browser tab title / filename
        buffer.seek(0)
        # dowload pdf name
        return send_file(
            buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="Possibility_Report.pdf",
        )

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@disease_bp.route("/download-ml-results", methods=["POST"])
def download_ml_results():
    """Download ML prediction results as PDF"""
    data = request.json

    try:
        disease_name = data.get("disease_name", "Unknown Disease")
        ml_probability = float(data.get("ml_probability", 0))
        prior_probability = float(data.get("prior_probability", 0))
        likelihood = float(data.get("likelihood", 0))
        posterior_probability = float(data.get("posterior_probability", 0))
        risk_level = data.get("risk_level", "Low Risk")
        missing_symptoms = data.get("missing_symptoms", [])

        # Create PDF
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=letter, topMargin=0.5 * inch, bottomMargin=0.5 * inch
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Heading1"],
            fontSize=24,
            textColor=colors.HexColor("#1f77b4"),
            spaceAfter=12,
            alignment=1,
        )

        story = []
        story.append(
            Paragraph("ML Disease Prediction Report\n(Bayesian Analysis)", title_style)
        )
        story.append(Spacer(1, 0.3 * inch))

        # Add timestamp
        timestamp_text = (
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        story.append(Paragraph(timestamp_text, styles["Normal"]))
        story.append(Spacer(1, 0.2 * inch))

        # Disease and ML Prediction
        story.append(Paragraph(f"<b>Disease:</b> {disease_name}", styles["Normal"]))
        story.append(Spacer(1, 0.1 * inch))
        story.append(
            Paragraph(
                f"<b>ML Prediction Probability:</b> {ml_probability:.2%}",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 0.2 * inch))

        # Create Bayesian Analysis table
        data_table = [
            ["Bayesian Analysis", "Value"],
            ["Prior Probability", f"{prior_probability:.4f}"],
            ["Likelihood", f"{likelihood:.4f}"],
            ["Posterior Probability", f"{posterior_probability:.4f}"],
            ["Risk Assessment", risk_level],
        ]

        table = Table(data_table, colWidths=[2.5 * inch, 2.5 * inch])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f77b4")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 12),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
                    ("GRID", (0, 0), (-1, -1), 1, colors.black),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#f0f0f0")],
                    ),
                ]
            )
        )

        story.append(table)
        story.append(Spacer(1, 0.3 * inch))

        # Add Missing Symptoms Table if present
        if missing_symptoms:
            story.append(Paragraph("<b>Missing Key Symptoms</b>", styles["Normal"]))
            story.append(Spacer(1, 0.1 * inch))

            ms_data = [["Symptom", "Importance"]]
            for item in missing_symptoms:
                ms_data.append([item["name"], f"{item['weight']*100:.0f}%"])

            ms_table = Table(ms_data, colWidths=[2.5 * inch, 2.5 * inch])
            ms_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e74c3c")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("GRID", (0, 0), (-1, -1), 1, colors.black),
                    ]
                )
            )
            story.append(ms_table)
            story.append(Spacer(1, 0.3 * inch))

        # Add risk color coding
        risk_color = (
            "#27ae60"
            if risk_level == "Low Risk"
            else ("#f39c12" if risk_level == "Moderate Risk" else "#e74c3c")
        )
        story.append(
            Paragraph(
                f"<font color='{risk_color}'><b>Risk Level: {risk_level}</b></font>",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 0.2 * inch))

        # Add disclaimer
        disclaimer = "<i>Note: This report is for educational purposes only. Always consult with healthcare professionals for medical advice.</i>"
        story.append(Paragraph(disclaimer, styles["Normal"]))

        doc.build(story)
        buffer.seek(0)

        filename = f"ml_prediction_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.pdf"
        return send_file(
            buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@disease_bp.route("/disease-detection-dashboard")
def disease_detection_dashboard():
    """Render the disease detection dashboard page"""
    # The types include the list of disease detection types available (Only "Eyes" for now)
    types = ["Eyes", "Skin"]
    return render_template("disease_detection_dashboard.html", types=types)


# ========== ML PREDICTION API ENDPOINTS ==========
# These endpoints provide real ML-based disease predictions


@disease_bp.route("/api/disease/<disease>/symptoms", methods=["GET"])
def get_disease_symptoms_api(disease):
    """
    Get symptoms associated with a specific disease.

    Args:
        disease: Disease name (e.g., "diabetes", "hypertension")

    Returns:
        JSON: {
            "disease": "diabetes",
            "symptoms": {
                "increased_thirst": "Increased Thirst",
                "frequent_urination": "Frequent Urination",
                ...
            }
        }
    """
    try:
        symptoms_dict = ml_model.get_disease_symptoms(disease)

        return (
            jsonify(
                {
                    "success": True,
                    "disease": disease,
                    "symptoms": symptoms_dict,
                    "total_symptoms": len(symptoms_dict),
                }
            ),
            200,
        )

    except ValueError as e:
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Disease '{disease}' not found",
                    "message": str(e),
                }
            ),
            404,
        )
    except (KeyError, AttributeError) as e:
        return (
            jsonify({"success": False, "error": "Invalid request", "message": str(e)}),
            400,
        )


@disease_bp.route("/api/predict/disease", methods=["POST"])
def predict_disease_api():
    """
    Make ML-based disease prediction based on symptoms and patient data.

    Request Body:
    {
        "disease": "diabetes",
        "symptoms": ["increased_thirst", "frequent_urination", "fatigue"],
        "age": 45,
        "height": 170,
        "weight": 75
    }

    Response:
    {
        "success": true,
        "prediction": {
            "disease": "diabetes",
            "raw_probability": 0.82,
            "calibrated_probability": 0.78,
            "confidence_score": 0.75,
            "symptoms_matched": 3,
            "total_symptoms": 10,
            "bmi": 25.9,
            "bmi_category": "Overweight"
        }
    }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({"success": False, "error": "No request body provided"}), 400

        disease = data.get("disease")
        symptoms = data.get("symptoms", [])
        age = data.get("age")
        height = data.get("height")
        weight = data.get("weight")

        # Validate inputs
        if not disease:
            return (
                jsonify({"success": False, "error": "Missing 'disease' parameter"}),
                400,
            )

        if not isinstance(symptoms, list):
            return (
                jsonify({"success": False, "error": "'symptoms' must be a list"}),
                400,
            )

        # Get prediction from ML model
        prediction = ml_model.predict_disease_probability(
            disease=disease,
            symptoms=symptoms,
            age=age,
            height_cm=height,
            weight_kg=weight,
        )

        return jsonify({"success": True, "prediction": prediction}), 200

    except ValueError as e:
        return (
            jsonify({"success": False, "error": "Invalid disease", "message": str(e)}),
            400,
        )
    except (KeyError, TypeError, RuntimeError, AttributeError) as e:
        return (
            jsonify(
                {"success": False, "error": "Prediction failed", "message": str(e)}
            ),
            500,
        )


@disease_bp.route("/api/predict/multiple", methods=["POST"])
def predict_multiple_diseases_api():
    """
    Get predictions for multiple diseases based on symptoms.

    Request Body:
    {
        "symptoms": ["increased_thirst", "frequent_urination", "fatigue"],
        "age": 45,
        "height": 170,
        "weight": 75
    }

    Response:
    {
        "success": true,
        "predictions": [
            {
                "disease": "diabetes",
                "calibrated_probability": 0.82,
                "confidence_score": 0.75,
                ...
            },
            {
                "disease": "hypertension",
                "calibrated_probability": 0.45,
                "confidence_score": 0.35,
                ...
            },
            ...
        ],
        "top_disease": "diabetes",
        "top_probability": 0.82
    }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({"success": False, "error": "No request body provided"}), 400

        symptoms = data.get("symptoms", [])
        age = data.get("age")
        height = data.get("height")
        weight = data.get("weight")

        if not isinstance(symptoms, list):
            return (
                jsonify({"success": False, "error": "'symptoms' must be a list"}),
                400,
            )

        if len(symptoms) == 0:
            return (
                jsonify(
                    {"success": False, "error": "At least one symptom must be provided"}
                ),
                400,
            )

        # Get predictions for all diseases
        predictions = ml_model.predict_multiple_diseases(symptoms)

        # Enhance predictions with age/weight data if provided
        if age is not None and height is not None and weight is not None:
            for pred in predictions:
                disease = pred["disease"]
                single_pred = ml_model.predict_disease_probability(
                    disease=disease,
                    symptoms=symptoms,
                    age=age,
                    height_cm=height,
                    weight_kg=weight,
                )
                # Update with calibrated probability from full prediction
                pred.update(
                    {
                        "calibrated_probability": single_pred["calibrated_probability"],
                        "confidence_score": single_pred["confidence_score"],
                        "bmi": single_pred.get("bmi"),
                        "bmi_category": single_pred.get("bmi_category"),
                    }
                )

        # Sort by calibrated probability
        predictions.sort(key=lambda x: x.get("calibrated_probability", 0), reverse=True)

        top_disease = predictions[0]["disease"] if predictions else None
        top_probability = (
            predictions[0].get("calibrated_probability", 0) if predictions else 0
        )

        return (
            jsonify(
                {
                    "success": True,
                    "predictions": predictions[:10],  # Return top 10
                    "total_predictions": len(predictions),
                    "top_disease": top_disease,
                    "top_probability": round(top_probability, 3),
                    "symptoms_provided": len(symptoms),
                }
            ),
            200,
        )

    except (KeyError, TypeError, RuntimeError, AttributeError) as e:
        return (
            jsonify(
                {"success": False, "error": "Prediction failed", "message": str(e)}
            ),
            500,
        )


@disease_bp.route("/api/diseases/list", methods=["GET"])
def get_available_diseases_api():
    """
    Get list of all available diseases.

    Response:
    {
        "success": true,
        "diseases": ["diabetes", "hypertension", "covid19", ...],
        "total_diseases": 34
    }
    """
    try:
        diseases = ml_model.get_available_diseases()

        return (
            jsonify(
                {"success": True, "diseases": diseases, "total_diseases": len(diseases)}
            ),
            200,
        )

    except Exception as e:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve diseases",
                    "message": str(e),
                }
            ),
            500,
        )


# ========== LEGACY API ENDPOINTS (for home.html compatibility) ==========
# These endpoints match the format expected by home.html dashboard


@disease_bp.route("/api/ml/symptoms/<disease>", methods=["GET"])
def get_ml_symptoms_legacy(disease):
    """
    Legacy endpoint: Get symptoms for disease prediction (home.html format).

    Response:
    {
        "success": true,
        "symptoms": [
            {"key": "fever", "name": "Fever"},
            {"key": "cough", "name": "Cough"},
            ...
        ]
    }
    """
    try:
        symptoms_dict = ml_model.get_disease_symptoms(disease)

        # Convert dict to list of objects for frontend
        symptoms_list = [
            {"key": key, "name": name} for key, name in symptoms_dict.items()
        ]

        return jsonify({"success": True, "symptoms": symptoms_list}), 200

    except ValueError as e:
        return (
            jsonify({"success": False, "error": f"Disease '{disease}' not found"}),
            404,
        )
    except Exception as e:
        return jsonify({"success": False, "error": "Failed to load symptoms"}), 500


@disease_bp.route("/api/ml/predict", methods=["POST"])
def predict_ml_legacy():
    """
    Legacy endpoint: Make ML disease prediction (home.html format).

    Request:
    {
        "disease": "diabetes",
        "symptoms": ["fever", "cough", "fatigue"],
        "age": 45,
        "height_cm": 170,
        "weight_kg": 75
    }

    Response:
    {
        "success": true,
        "disease": "diabetes",
        "ml_prediction": {
            "raw_probability": 82.5,
            "missing_symptoms": [
                {"name": "Symptom Name", "weight": 0.85},
                ...
            ]
        },
        "bayesian_analysis": {
            "prior": 15.5,
            "likelihood": 75.2,
            "posterior": 68.3
        },
        "risk_assessment": {
            "level": "High",
            "color": "danger",
            "description": "Based on symptoms and analysis..."
        }
    }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({"success": False, "error": "No request body"}), 400

        disease = data.get("disease")
        symptoms = data.get("symptoms", [])
        age = data.get("age")
        height_cm = data.get("height_cm")
        weight_kg = data.get("weight_kg")

        if not disease or not symptoms:
            return (
                jsonify({"success": False, "error": "Missing disease or symptoms"}),
                400,
            )

        # Get ML prediction
        prediction = ml_model.predict_disease_probability(
            disease=disease,
            symptoms=symptoms,
            age=age,
            height_cm=height_cm,
            weight_kg=weight_kg,
        )

        # Convert height and weight to proper names
        height = height_cm if height_cm else None
        weight = weight_kg if weight_kg else None

        # Get all symptoms for the disease to identify missing ones
        all_symptoms_dict = ml_model.get_disease_symptoms(disease)
        all_symptoms_keys = list(all_symptoms_dict.keys())

        # Identify missing symptoms
        missing_symptoms = []
        disease_weights = ml_model.disease_weights.get(
            ml_model._get_disease_key(disease), {}
        )
        symptom_weights = disease_weights.get("symptoms", {})

        for symptom_key, weight in symptom_weights.items():
            if symptom_key not in symptoms:
                symptom_name = all_symptoms_dict.get(
                    symptom_key, symptom_key.replace("_", " ").title()
                )
                missing_symptoms.append({"name": symptom_name, "weight": weight})

        # Sort missing symptoms by weight (highest first)
        missing_symptoms.sort(key=lambda x: x["weight"], reverse=True)

        # Extract values for response
        raw_probability = prediction.get("raw_probability", 0)
        calibrated_probability = prediction.get("calibrated_probability", 0)

        # Convert to percentages (0-100)
        raw_prob_percent = round(raw_probability * 100, 1)
        cal_prob_percent = round(calibrated_probability * 100, 1)

        # Determine risk level and color based on probability
        if cal_prob_percent >= 70:
            risk_level = "High"
            risk_color = "danger"
        elif cal_prob_percent >= 40:
            risk_level = "Moderate"
            risk_color = "warning"
        else:
            risk_level = "Low"
            risk_color = "success"

        # Construct response in format expected by displayResults()
        return (
            jsonify(
                {
                    "success": True,
                    "disease": disease,
                    "ml_prediction": {
                        "raw_probability": raw_prob_percent,
                        "calibrated_probability": cal_prob_percent,
                        "missing_symptoms": missing_symptoms[:5],  # Top 5 missing
                    },
                    "bayesian_analysis": {
                        "prior": round(prediction.get("bayesian_prior", 0) * 100, 1),
                        "likelihood": round(
                            prediction.get("bayesian_likelihood", 0) * 100, 1
                        ),
                        "posterior": round(
                            prediction.get("bayesian_posterior", 0) * 100, 1
                        ),
                    },
                    "risk_assessment": {
                        "level": risk_level,
                        "color": risk_color,
                        "description": f"Based on {len(symptoms)} selected symptoms. "
                        f"Calibrated probability: {cal_prob_percent}%. "
                        f"Review missing symptoms for better accuracy.",
                    },
                }
            ),
            200,
        )

    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except (KeyError, TypeError, RuntimeError, AttributeError) as e:
        logger.exception("Prediction endpoint error: %s", str(e))
        return jsonify({"success": False, "error": "Prediction failed"}), 500
