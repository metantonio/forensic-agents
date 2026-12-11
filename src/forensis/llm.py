"""Cliente LLM opcional (Ollama local, OpenAI-compatible y Google Gemini) vía httpx.

Usos:
  1. Mapeo automático de columnas para CSVs con esquemas desconocidos.
  2. Agente cualitativo opcional (`llm_forensic_analyst`) que sintetiza hallazgos
     estadísticos y propone comprobaciones externas (sin reemplazar los p-valores).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from .agents.utils import CANONICAL_COLUMNS
from .models import CaseFile, Finding

DEFAULT_MODELS = {
    "ollama": "llama3.2",
    "openai_compat": "gpt-4o-mini",
    "gemini": "gemini-2.0-flash",
}

DEFAULT_BASE_URLS = {
    "ollama": "http://127.0.0.1:11434",
    "openai_compat": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}


@dataclass
class LLMConfig:
    provider: str = "ollama"          # ollama | openai_compat | gemini
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    timeout: float = 600.0
    lang: str = "es"

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None = None) -> "LLMConfig":
        d = data or {}
        provider = str(d.get("provider") or os.getenv("FORENSIS_LLM_PROVIDER") or "ollama").strip().lower()
        if provider not in DEFAULT_MODELS:
            provider = "ollama"

        base_url = str(
            d.get("base_url")
            or os.getenv("FORENSIS_LLM_BASE_URL")
            or DEFAULT_BASE_URLS[provider]
        ).strip().rstrip("/")

        model = str(
            d.get("model")
            or os.getenv("FORENSIS_LLM_MODEL")
            or DEFAULT_MODELS[provider]
        ).strip()

        api_key = str(d.get("api_key") or os.getenv("FORENSIS_LLM_API_KEY") or "").strip()
        if not api_key:
            if provider == "openai_compat":
                api_key = os.getenv("OPENAI_API_KEY", "").strip()
            elif provider == "gemini":
                api_key = os.getenv("GEMINI_API_KEY", "").strip()

        default_timeout = 600.0 if _is_local_url(base_url) else 120.0
        raw_timeout = d.get("timeout") or os.getenv("FORENSIS_LLM_TIMEOUT")
        timeout = float(raw_timeout) if raw_timeout else default_timeout
        lang = "en" if str(d.get("lang") or "es").lower().startswith("en") else "es"
        return cls(
            provider=provider, base_url=base_url, model=model,
            api_key=api_key, timeout=timeout, lang=lang,
        )


def _strip_think_tags(text: str) -> str:
    """Elimina bloques <think>...</think> que emiten modelos de razonamiento."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    # Si quedó un <think> sin cerrar por corte de tokens, conservar el contenido tras la etiqueta
    cleaned = re.sub(r"^<think>\s*", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned


def _extract_json_block(text: str) -> dict[str, Any]:
    """Extrae un objeto JSON aunque venga envuelto en ```json ... ``` o tras <think>."""
    cleaned = _strip_think_tags(text)
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)


def _is_local_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1", "0.0.0.0")


def _http_client(url: str, timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, trust_env=not _is_local_url(url))


def _discover_models(provider: str, base_url: str, api_key: str = "") -> list[str]:
    try:
        with _http_client(base_url, timeout=5.0) as client:
            if provider == "ollama":
                r = client.get(f"{base_url}/api/tags")
                if r.is_success:
                    return [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
            elif provider == "openai_compat":
                headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
                models_url = f"{base_url}/models" if base_url.endswith("/v1") else f"{base_url}/v1/models"
                r = client.get(models_url, headers=headers)
                if r.is_success:
                    return [m.get("id", "") for m in r.json().get("data", []) if m.get("id")]
    except Exception:
        pass
    return []


def llm_chat(
    system_prompt: str,
    user_prompt: str,
    config: LLMConfig,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> str:
    """Envía una solicitud de chat al proveedor LLM configurado y devuelve el texto."""
    if config.provider == "ollama":
        url = f"{config.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": config.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if max_tokens is not None:
            payload["options"] = {"num_predict": max_tokens}
        if json_mode:
            payload["format"] = "json"
        with _http_client(url, timeout=config.timeout) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return str(data.get("message", {}).get("content", "")).strip()

    if config.provider == "openai_compat":
        if config.base_url.endswith("/chat/completions"):
            urls = [config.base_url]
        elif config.base_url.endswith("/v1"):
            urls = [f"{config.base_url}/chat/completions"]
        else:
            urls = [f"{config.base_url}/v1/chat/completions", f"{config.base_url}/chat/completions"]

        headers = {"Content-Type": "application/json"}
        if config.api_key:
            headers["Authorization"] = f"Bearer {config.api_key}"
        payload = {
            "model": config.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_exc: Exception | None = None
        with _http_client(config.base_url, timeout=config.timeout) as client:
            for url in urls:
                try:
                    resp = client.post(url, json=payload, headers=headers)
                    if resp.status_code == 404 and url != urls[-1]:
                        continue
                    if resp.status_code in (400, 422) and "response_format" in payload:
                        fallback_payload = {k: v for k, v in payload.items() if k != "response_format"}
                        resp = client.post(url, json=fallback_payload, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()
                    msg = data["choices"][0]["message"]
                    return str(msg.get("content") or msg.get("reasoning_content") or "").strip()
                except Exception as exc:
                    last_exc = exc
        raise last_exc or RuntimeError("No se pudo conectar al endpoint OpenAI-compatible.")

    if config.provider == "gemini":
        if not config.api_key:
            raise ValueError("Gemini requiere una API key (api_key o GEMINI_API_KEY).")
        url = f"{config.base_url}/models/{config.model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        with _http_client(url, timeout=config.timeout) as client:
            resp = client.post(url, params={"key": config.api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(str(p.get("text", "")) for p in parts).strip()

    raise ValueError(f"Proveedor LLM no soportado: {config.provider}")


def test_llm_connection(config: LLMConfig) -> dict[str, Any]:
    """Prueba la conexión con el LLM, autodetecta protocolo local y modelo cargado."""
    effective = LLMConfig(
        provider=config.provider,
        base_url=config.base_url,
        model=config.model,
        api_key=config.api_key,
        timeout=config.timeout,
    )
    available_models = _discover_models(effective.provider, effective.base_url, effective.api_key)

    # Si está en modo ollama pero el servidor local habla OpenAI (/v1/models), autodetectarlo
    if effective.provider == "ollama" and not available_models:
        oai_models = _discover_models("openai_compat", effective.base_url, effective.api_key)
        if oai_models:
            effective.provider = "openai_compat"
            available_models = oai_models

    # Si el modelo configurado no existe en el servidor local, usar el primero disponible
    if available_models and effective.model not in available_models:
        effective.model = available_models[0]

    reply = llm_chat(
        "You are a connectivity test assistant.",
        "Reply with the single word OK.",
        effective,
        json_mode=False,
    )
    return {
        "ok": True,
        "provider": effective.provider,
        "base_url": effective.base_url,
        "model": effective.model,
        "reply": reply[:120],
        "available_models": available_models[:20],
    }


def suggest_column_mapping_llm(
    columns: list[str],
    sample_rows: list[dict[str, Any]],
    config: LLMConfig,
) -> dict[str, Any]:
    """Usa el LLM configurado para mapear columnas desconocidas a los roles canónicos de Forensis."""
    canonical_desc = {
        k: {"kinds": v["kinds"], "description": v["label_en"]}
        for k, v in CANONICAL_COLUMNS.items()
    }
    system_prompt = (
        "You are a forensic data schema mapper. Map raw dataset columns to Forensis canonical roles. "
        "Return ONLY valid JSON with keys: "
        '{"detected_kind": "reviews"|"accounting"|"unknown", '
        '"mapping": {"<canonical_role>": "<exact_raw_column_name>"}, '
        '"notes": "short explanation"}. '
        "Only include roles that clearly match an existing raw column. Never invent column names."
    )
    user_prompt = json.dumps({
        "canonical_roles": canonical_desc,
        "raw_columns": columns,
        "sample_rows": sample_rows[:5],
    }, ensure_ascii=False, default=str)

    raw = llm_chat(system_prompt, user_prompt, config, json_mode=True)
    parsed = _extract_json_block(raw)

    valid_cols = set(columns)
    clean_mapping: dict[str, str] = {}
    for role, col in (parsed.get("mapping") or {}).items():
        if role in CANONICAL_COLUMNS and isinstance(col, str) and col in valid_cols:
            clean_mapping[role] = col

    detected_kind = str(parsed.get("detected_kind") or "unknown").lower()
    if detected_kind not in ("reviews", "accounting", "unknown"):
        detected_kind = "unknown"

    return {
        "detected_kind": detected_kind,
        "mapping": clean_mapping,
        "notes": str(parsed.get("notes") or ""),
        "provider": config.provider,
        "model": config.model,
    }


def _compact_value(val: Any, max_items: int = 5, max_str: int = 160) -> Any:
    if isinstance(val, str):
        return val if len(val) <= max_str else val[:max_str] + "…"
    if isinstance(val, dict):
        items = list(val.items())[:max_items]
        out = {str(k): _compact_value(v, max_items=max_items, max_str=max_str) for k, v in items}
        if len(val) > max_items:
            out["_truncated"] = len(val) - max_items
        return out
    if isinstance(val, (list, tuple)):
        out = [_compact_value(v, max_items=max_items, max_str=max_str) for v in val[:max_items]]
        return out
    return val


def analyze_findings_llm(case: CaseFile, config: LLMConfig, max_prompt_chars: int = 6000) -> Finding:
    """Genera una síntesis forense cualitativa bilingüe sobre los hallazgos estadísticos."""
    target_lang_name = "English" if config.lang == "en" else "Spanish"
    system_prompt = (
        "You are a senior forensic data auditor assisting an expert witness. "
        "Synthesize the statistical findings concisely and conservatively: NEVER claim mathematical "
        "proof of fraud or astronomical probabilities. Focus on cross-indicator convergence, plausible "
        "benign explanations, and concrete external verification steps (logs, invoices, IPs, ERP). "
        f"Write 'hypotheses' and 'recommended_checks' in {target_lang_name}. "
        "You may use light Markdown formatting (bold, bullet points) inside summaries. "
        "Return ONLY valid JSON with keys: "
        '{"title_es": str, "title_en": str, "summary_es": str, "summary_en": str, '
        '"severity": "info"|"bajo"|"medio"|"alto", '
        '"hypotheses": [str], "recommended_checks": [str]}.'
    )
    compact_findings = []
    budget = max_prompt_chars
    for f in case.findings[:12]:
        item = {
            "agent": f.agent,
            "subject": f.subject,
            "severity": f.severity,
            "title": f.localized("title", "en"),
            "description": _compact_value(f.localized("description", "en"), max_str=220),
            "statistics": _compact_value(f.statistics, max_items=5, max_str=120),
        }
        encoded_len = len(json.dumps(item, ensure_ascii=False, default=str))
        if compact_findings and encoded_len > budget:
            break
        compact_findings.append(item)
        budget -= encoded_len

    user_prompt = json.dumps({
        "dataset_kind": case.dataset_kind,
        "row_count": case.custody.row_count if case.custody else 0,
        "columns": (case.custody.columns[:25] if case.custody else []),
        "combined_evidence": _compact_value(case.combined_evidence, max_items=6, max_str=160),
        "findings": compact_findings,
    }, ensure_ascii=False, default=str)

    raw = llm_chat(system_prompt, user_prompt, config, json_mode=True)
    cleaned_raw = _strip_think_tags(raw)
    if not cleaned_raw:
        raise ValueError(
            "El LLM devolvió una respuesta vacía (si usas un modelo de razonamiento, "
            "puede haber consumido el límite de tokens pensando)."
        )
    try:
        parsed = _extract_json_block(cleaned_raw)
    except Exception:
        # Fallback: algunos modelos locales responden en prosa en lugar de JSON estricto.
        parsed = {
            "title_es": "Síntesis cualitativa asistida por LLM",
            "title_en": "LLM-assisted qualitative forensic synthesis",
            "summary_es": cleaned_raw[:2500],
            "summary_en": cleaned_raw[:2500],
            "severity": "info",
            "hypotheses": [],
            "recommended_checks": [],
        }

    sev = str(parsed.get("severity") or "info").lower()
    if sev not in ("info", "bajo", "medio", "alto"):
        sev = "info"

    title_es = str(parsed.get("title_es") or "Síntesis cualitativa asistida por LLM")
    title_en = str(parsed.get("title_en") or "LLM-assisted qualitative forensic synthesis")
    desc_es = str(parsed.get("summary_es") or "")
    desc_en = str(parsed.get("summary_en") or desc_es)

    return Finding(
        agent="llm_forensic_analyst",
        dataset=case.custody.source_description if case.custody else "dataset",
        subject="sintesis_llm",
        title=title_es,
        description=desc_es,
        severity=sev,
        statistics={
            "provider": config.provider,
            "model": config.model,
            "hypotheses": parsed.get("hypotheses") or [],
            "recommended_checks": parsed.get("recommended_checks") or [],
        },
        samples=[],
        methodology=(
            f"Síntesis cualitativa con LLM ({config.provider} / {config.model}) sobre los hallazgos "
            "estadísticos previos; complemento interpretativo sin valor de p-valor independiente."
        ),
        translations={
            "en": {
                "title": title_en,
                "description": desc_en,
                "methodology": (
                    f"Qualitative synthesis using LLM ({config.provider} / {config.model}) over prior "
                    "statistical findings; interpretive complement with no independent p-value."
                ),
            }
        },
    )


def explain_section_llm(
    section_id: str,
    section_title: str,
    section_payload: dict[str, Any],
    lang: str,
    config: LLMConfig,
) -> dict[str, Any]:
    """Explica en detalle una sección o hallazgo del informe pericial y qué sugiere la matemática."""
    is_en = str(lang).lower().startswith("en")
    if is_en:
        system_prompt = (
            "You are a senior forensic data scientist and expert witness explaining a section of a "
            "forensic report to an auditor or legal team. Respond ONLY in English using clear "
            "Markdown (short headings, bold key metrics, bullet points). "
            "Explain in detail: (1) what is happening in this section in plain language, "
            "(2) what the mathematical/statistical metrics actually mean and suggest (e.g. p-values, "
            "chi-squared, Fisher's combined test, KS test, Poisson, binomial, Benford, cosine "
            "similarity, SHA-256), (3) important caveats and plausible benign explanations without "
            "ever claiming mathematical proof of fraud, and (4) concrete next verification steps."
        )
    else:
        system_prompt = (
            "Eres un científico de datos forense y perito judicial explicando una sección de un "
            "informe pericial a un auditor o equipo legal. Responde ÚNICAMENTE en español usando "
            "Markdown claro (subtítulos cortos, métricas clave en negrita, listas con viñetas). "
            "Explica en detalle: (1) qué está ocurriendo en esta sección en lenguaje claro, "
            "(2) qué significan y qué sugieren realmente las métricas matemáticas/estadísticas "
            "(p-valores, chi², prueba combinada de Fisher, KS, Poisson, binomial, Benford, "
            "similitud coseno, SHA-256), (3) limitaciones importantes y posibles explicaciones "
            "legítimas sin afirmar nunca una demostración matemática de fraude, y (4) pasos "
            "concretos de verificación externa."
        )

    compact_payload = _compact_value(section_payload, max_items=10, max_str=300)
    user_prompt = json.dumps({
        "section_id": section_id,
        "section_title": section_title,
        "data": compact_payload,
    }, ensure_ascii=False, default=str)[:7000]

    raw = llm_chat(system_prompt, user_prompt, config, json_mode=False)
    cleaned = _strip_think_tags(raw)
    if not cleaned:
        raise ValueError(
            "The LLM returned an empty response." if is_en
            else "El LLM devolvió una respuesta vacía."
        )
    return {
        "section_id": section_id,
        "explanation": cleaned,
        "provider": config.provider,
        "model": config.model,
        "lang": "en" if is_en else "es",
    }
