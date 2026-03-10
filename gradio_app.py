#!/usr/bin/env python3
"""Gradio app: production-style chatbot + assessment dashboard."""

from __future__ import annotations

import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import time
import uuid
from typing import Any

import gradio as gr
import pandas as pd
import requests

from src.astro.eval_harness import EvalRunConfig, run_assessment


ROOT = Path(__file__).resolve().parent
DEFAULT_SCRIPTS = ROOT / "tests" / "eval" / "assessment_queries_2_histories_5_queries.json"
OUTPUT_DIR = ROOT / "assessment_outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


def _normalize_base_url(api_base_url: str) -> str:
    base = (api_base_url or "").strip().rstrip("/")
    if not base:
        raise ValueError("FastAPI base URL is required. Example: http://localhost:8000")
    return base


def _request_json(
    method: str,
    api_base_url: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 60,
    retries: int = 2,
) -> dict[str, Any]:
    base = _normalize_base_url(api_base_url)
    url = f"{base}{path}"
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        try:
            response = requests.request(
                method=method,
                url=url,
                json=json_body,
                params=params,
                timeout=timeout,
            )
            if response.status_code >= 500 and attempt < retries:
                time.sleep(1.2 * (attempt + 1))
                continue
            response.raise_for_status()
            if response.text:
                return response.json()
            return {}
        except Exception as e:
            last_error = e
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise RuntimeError(f"{method} {url} failed: {e}") from e

    raise RuntimeError(f"Request failed: {last_error}")


def check_health(api_base_url: str) -> str:
    try:
        payload = _request_json("GET", api_base_url, "/health", timeout=20, retries=1)
        return (
            "Healthy\n"
            f"Provider: {payload.get('llm_provider', 'unknown')}\n"
            f"Chroma: {payload.get('chroma_status', 'unknown')}\n"
            f"Session Store: {payload.get('session_store', 'unknown')}"
        )
    except Exception as e:
        return f"Health check failed: {e}"


def _build_profile(
    name: str,
    birth_date: str,
    birth_time: str,
    birth_place: str,
    preferred_language: str,
) -> dict[str, Any]:
    if not (name or "").strip():
        raise ValueError("Name is required.")
    if not (birth_date or "").strip():
        raise ValueError("Birth date is required in YYYY-MM-DD format.")

    profile = {
        "name": name.strip(),
        "birth_date": birth_date.strip(),
        "preferred_language": (preferred_language or "en").strip(),
    }
    if (birth_time or "").strip():
        profile["birth_time"] = birth_time.strip()
    if (birth_place or "").strip():
        profile["birth_place"] = birth_place.strip()
    return profile


def send_chat_message(
    api_base_url: str,
    session_id: str,
    name: str,
    birth_date: str,
    birth_time: str,
    birth_place: str,
    preferred_language: str,
    user_message: str,
    history: list[dict[str, str]] | None,
):
    try:
        if not (user_message or "").strip():
            raise ValueError("Please type a message.")

        profile = _build_profile(name, birth_date, birth_time, birth_place, preferred_language)
        sid = (session_id or "").strip() or f"gradio-{uuid.uuid4().hex[:12]}"

        payload = {
            "session_id": sid,
            "message": user_message.strip(),
            "user_profile": profile,
        }
        data = _request_json("POST", api_base_url, "/chat", json_body=payload, timeout=90, retries=1)

        updated_history = list(history or [])
        updated_history.append({"role": "user", "content": user_message.strip()})
        updated_history.append({"role": "assistant", "content": data.get("response", "")})

        context_used = data.get("context_used", []) or []
        context_text = ", ".join(context_used) if context_used else "none"
        meta = (
            f"Session: {sid}\n"
            f"Intent: {data.get('intent_detected', 'unknown')}\n"
            f"Retrieval used: {data.get('retrieval_used', False)}\n"
            f"Context tags: {context_text}\n"
            f"Turn: {data.get('turn_number', '-')}"
        )

        return updated_history, "", sid, meta, ""
    except Exception as e:
        return history or [], user_message, session_id, "", f"Send failed: {e}"


def clear_session_ui(api_base_url: str, session_id: str):
    sid = (session_id or "").strip()
    if not sid:
        return [], "", "No active session to clear.", ""
    try:
        _request_json("DELETE", api_base_url, f"/session/{sid}", timeout=20, retries=1)
        return [], "", f"Session {sid} cleared.", ""
    except Exception as e:
        return [], sid, "", f"Clear failed: {e}"


def send_report_ui(api_base_url: str, session_id: str, recipient_email: str, clear_after_send: bool):
    sid = (session_id or "").strip()
    email = (recipient_email or "").strip()
    if not sid:
        return "", "Session ID is required.", ""
    if not email:
        return "", "Recipient email is required.", ""

    try:
        report_result = _request_json(
            "POST",
            api_base_url,
            f"/report/{sid}",
            params={"email": email},
            timeout=40,
            retries=1,
        )
        analytics = _request_json("GET", api_base_url, f"/analytics/{sid}", timeout=20, retries=1)

        status = f"Report status: {report_result.get('status', 'unknown')} | recipient: {email}"
        if clear_after_send:
            _request_json("DELETE", api_base_url, f"/session/{sid}", timeout=20, retries=1)
            status += " | session cleared"

        return json.dumps(analytics, indent=2, ensure_ascii=False), status, ""
    except Exception as e:
        return "", "", f"Report send failed: {e}"


def run_assessment_ui(api_base_url: str, provider: str, sleep_seconds: int):
    try:
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        turns_csv = OUTPUT_DIR / f"gradio_assessment_turns_{timestamp}.csv"
        summary_csv = OUTPUT_DIR / f"gradio_assessment_summary_{timestamp}.csv"
        report_md = OUTPUT_DIR / f"gradio_assessment_report_{timestamp}.md"

        config = EvalRunConfig(
            scripts_path=DEFAULT_SCRIPTS,
            turns_csv=turns_csv,
            summary_csv=summary_csv,
            markdown_report=report_md,
            llm_provider=provider.strip() or "gemini",
            sleep_seconds=max(int(sleep_seconds), 0),
            api_base_url=_normalize_base_url(api_base_url),
        )
        result = asyncio.run(run_assessment(config))

        turns_df = pd.read_csv(turns_csv)
        summary_df = pd.read_csv(summary_csv)
        summary_text = (
            f"Queries: {result['turn_count']} | Conversations: {result['conversation_count']}\n"
            f"Avg score: {result['avg_overall']} | Avg latency(ms): {result['avg_latency_ms']}\n"
            f"Intent accuracy: {result['intent_accuracy']} | Retrieval accuracy: {result['retrieval_accuracy']}"
        )

        return summary_text, turns_df, summary_df, str(turns_csv), str(summary_csv), str(report_md), ""
    except Exception as e:
        return "", pd.DataFrame(), pd.DataFrame(), None, None, None, f"Assessment failed: {e}"


with gr.Blocks(title="Astro Insight Agent Console") as demo:
    gr.Markdown(
        """
        # Astro Insight Agent Console
        Production-style chatbot + evaluation dashboard for the Astro Conversational Insight Agent.
        """
    )

    api_base_url = gr.Textbox(
        label="FastAPI Base URL",
        value="http://localhost:8000",
        placeholder="Example: http://localhost:8000",
    )
    health_btn = gr.Button("Check API Health", variant="secondary")
    health_out = gr.Textbox(label="Health Status")
    health_btn.click(check_health, inputs=[api_base_url], outputs=[health_out])

    with gr.Tabs():
        with gr.Tab("Chatbot"):
            with gr.Row():
                session_id = gr.Textbox(label="Session ID", value="")
                recipient_email = gr.Textbox(label="Report Recipient Email", value="")
                clear_after_send = gr.Checkbox(label="Clear session after sending report", value=True)

            with gr.Row():
                name = gr.Textbox(label="Name", value="Ritika")
                birth_date = gr.Textbox(label="Birth Date (YYYY-MM-DD)", value="1995-08-20")
                birth_time = gr.Textbox(label="Birth Time (HH:MM)", value="14:30")
                birth_place = gr.Textbox(label="Birth Place", value="Jaipur, India")
                preferred_language = gr.Dropdown(choices=["en", "hi"], value="en", label="Language")

            chatbox = gr.Chatbot(label="Astro Chat", height=460)
            user_message = gr.Textbox(label="Your Message", placeholder="Ask your astrology question...", lines=2)

            with gr.Row():
                send_btn = gr.Button("Send", variant="primary")
                clear_btn = gr.Button("Clear Session", variant="secondary")
                report_btn = gr.Button("End Session + Send Email Report", variant="secondary")

            turn_meta = gr.Textbox(label="Last Turn Metadata", lines=6)
            analytics_json = gr.Code(label="Session Analytics", language="json")
            chat_error = gr.Textbox(label="Chat/Error Log")

            send_btn.click(
                send_chat_message,
                inputs=[
                    api_base_url,
                    session_id,
                    name,
                    birth_date,
                    birth_time,
                    birth_place,
                    preferred_language,
                    user_message,
                    chatbox,
                ],
                outputs=[chatbox, user_message, session_id, turn_meta, chat_error],
            )
            user_message.submit(
                send_chat_message,
                inputs=[
                    api_base_url,
                    session_id,
                    name,
                    birth_date,
                    birth_time,
                    birth_place,
                    preferred_language,
                    user_message,
                    chatbox,
                ],
                outputs=[chatbox, user_message, session_id, turn_meta, chat_error],
            )
            clear_btn.click(
                clear_session_ui,
                inputs=[api_base_url, session_id],
                outputs=[chatbox, session_id, turn_meta, chat_error],
            )
            report_btn.click(
                send_report_ui,
                inputs=[api_base_url, session_id, recipient_email, clear_after_send],
                outputs=[analytics_json, turn_meta, chat_error],
            )

        with gr.Tab("Assessment"):
            provider = gr.Textbox(label="LLM Provider", value="gemini")
            sleep_seconds = gr.Slider(
                label="Sleep between queries (seconds)",
                minimum=0,
                maximum=30,
                step=1,
                value=10,
            )
            run_btn = gr.Button("Run 5-Query Assessment", variant="primary")
            summary_out = gr.Textbox(label="Assessment Summary")
            turns_table = gr.Dataframe(label="Per-turn Results")
            summary_table = gr.Dataframe(label="Conversation Summary")
            turns_file = gr.File(label="Turns CSV")
            summary_file = gr.File(label="Summary CSV")
            report_file = gr.File(label="Markdown Report")
            assessment_error = gr.Textbox(label="Assessment/Error Log")

            run_btn.click(
                run_assessment_ui,
                inputs=[api_base_url, provider, sleep_seconds],
                outputs=[
                    summary_out,
                    turns_table,
                    summary_table,
                    turns_file,
                    summary_file,
                    report_file,
                    assessment_error,
                ],
            )


if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0",
        server_port=int(os.getenv("GRADIO_SERVER_PORT", "7860")),
    )
