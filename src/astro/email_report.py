"""Session email reports via Resend — sends beautiful HTML summary after conversations."""

import logging
from datetime import datetime

from .config import get_settings
from .observability import SessionAnalytics

logger = logging.getLogger(__name__)


def _build_html_report(session: dict, analytics: SessionAnalytics) -> str:
    """Build a beautiful HTML email report for a session."""
    profile = session.get("user_profile", {})
    name = profile.get("name", "User")
    zodiac = profile.get("sun_sign", "Unknown")
    moon = profile.get("moon_sign", "Unknown")
    topics = session.get("topics_discussed", [])
    summary = session.get("conversation_summary", "")
    turn_count = session.get("turn_count", 0)

    # Build conversation excerpt (last 6 messages)
    messages = session.get("messages", [])[-6:]
    conversation_html = ""
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")[:300]
        if role == "user":
            conversation_html += f'<div style="background:#f0f4ff;padding:12px;border-radius:8px;margin:8px 0;"><b>You:</b> {content}</div>'
        else:
            conversation_html += f'<div style="background:#f0fff4;padding:12px;border-radius:8px;margin:8px 0;"><b>Astro:</b> {content}</div>'

    topics_html = "".join(f'<span style="background:#e8eaff;padding:4px 12px;border-radius:16px;margin:4px;display:inline-block;font-size:13px;">{t}</span>' for t in topics[:10])

    # Metrics
    avg_latency = round(analytics.avg_latency_ms) if analytics.avg_latency_ms else 0
    total_cost = round(analytics.total_estimated_cost_usd, 6)
    retrieval_rate = round(analytics.retrieval_hit_rate * 100)
    eval_score = round(analytics.avg_self_eval_score, 2)

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family:'Segoe UI',Tahoma,Geneva,Verdana,sans-serif;max-width:640px;margin:0 auto;padding:20px;color:#1a1a2e;">

<div style="text-align:center;padding:30px 0;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);border-radius:16px;color:white;margin-bottom:24px;">
  <h1 style="margin:0;font-size:28px;">Astro Insight Report</h1>
  <p style="margin:8px 0 0;opacity:0.9;">{name}'s Session Summary</p>
  <p style="margin:12px 0 0;opacity:0.8;font-size:13px;">Powered by <a href="https://www.mynaksh.com/" style="color:#fff;text-decoration:underline;">MyNaksh</a></p>
</div>

<div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;margin-bottom:16px;">
  <h2 style="margin-top:0;color:#4a5568;">Your Profile</h2>
  <table style="width:100%;border-collapse:collapse;">
    <tr><td style="padding:8px 0;color:#718096;">Sun Sign</td><td style="padding:8px 0;font-weight:600;">{zodiac}</td></tr>
    <tr><td style="padding:8px 0;color:#718096;">Moon Sign</td><td style="padding:8px 0;font-weight:600;">{moon}</td></tr>
    <tr><td style="padding:8px 0;color:#718096;">Birth Date</td><td style="padding:8px 0;">{profile.get('birth_date', 'N/A')}</td></tr>
    <tr><td style="padding:8px 0;color:#718096;">Total Turns</td><td style="padding:8px 0;font-weight:600;">{turn_count}</td></tr>
  </table>
</div>

<div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;margin-bottom:16px;">
  <h2 style="margin-top:0;color:#4a5568;">Topics Explored</h2>
  <div>{topics_html or '<span style="color:#a0aec0;">No topics recorded</span>'}</div>
</div>

<div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;margin-bottom:16px;">
  <h2 style="margin-top:0;color:#4a5568;">Session Metrics</h2>
  <div style="display:flex;flex-wrap:wrap;gap:12px;">
    <div style="flex:1;min-width:120px;background:#f7fafc;padding:16px;border-radius:8px;text-align:center;">
      <div style="font-size:24px;font-weight:700;color:#667eea;">{avg_latency}ms</div>
      <div style="font-size:12px;color:#718096;">Avg Latency</div>
    </div>
    <div style="flex:1;min-width:120px;background:#f7fafc;padding:16px;border-radius:8px;text-align:center;">
      <div style="font-size:24px;font-weight:700;color:#48bb78;">{retrieval_rate}%</div>
      <div style="font-size:12px;color:#718096;">RAG Hit Rate</div>
    </div>
    <div style="flex:1;min-width:120px;background:#f7fafc;padding:16px;border-radius:8px;text-align:center;">
      <div style="font-size:24px;font-weight:700;color:#ed8936;">${total_cost}</div>
      <div style="font-size:12px;color:#718096;">Est. Cost</div>
    </div>
    <div style="flex:1;min-width:120px;background:#f7fafc;padding:16px;border-radius:8px;text-align:center;">
      <div style="font-size:24px;font-weight:700;color:#9f7aea;">{eval_score}</div>
      <div style="font-size:12px;color:#718096;">Quality Score</div>
    </div>
  </div>
</div>

{"<div style='background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;margin-bottom:16px;'><h2 style='margin-top:0;color:#4a5568;'>Conversation Summary</h2><p style='color:#4a5568;line-height:1.6;'>" + summary + "</p></div>" if summary else ""}

<div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px;margin-bottom:16px;">
  <h2 style="margin-top:0;color:#4a5568;">Recent Conversation</h2>
  {conversation_html or '<p style="color:#a0aec0;">No messages recorded</p>'}
</div>

<div style="text-align:center;padding:24px;color:#a0aec0;font-size:12px;">
  <p>Generated by <a href="https://www.mynaksh.com/" style="color:#667eea;text-decoration:none;">MyNaksh</a> — Astro Conversational Insight Agent</p>
  <p style="margin:4px 0;"><a href="https://www.mynaksh.com/" style="color:#667eea;text-decoration:none;font-weight:600;">www.mynaksh.com</a></p>
  <p>{datetime.utcnow().strftime('%B %d, %Y at %H:%M UTC')}</p>
</div>

</body>
</html>"""


async def send_session_report(
    session: dict,
    analytics: SessionAnalytics,
    recipient_email: str,
) -> dict:
    """Send session report email via Resend."""
    settings = get_settings()

    if not settings.resend_api_key:
        logger.warning("Resend API key not configured. Skipping email report.")
        return {"status": "skipped", "reason": "no_api_key"}

    try:
        import resend
        resend.api_key = settings.resend_api_key

        profile = session.get("user_profile", {})
        name = profile.get("name", "User")
        zodiac = profile.get("sun_sign", "Unknown")

        html = _build_html_report(session, analytics)

        params = {
            "from": settings.resend_from_email,
            "to": [recipient_email],
            "subject": f"Your Astro Insight Report — {zodiac} Reading for {name}",
            "html": html,
        }

        result = resend.Emails.send(params)
        logger.info(f"Session report sent to {recipient_email}: {result}")
        return {"status": "sent", "email_id": result.get("id", ""), "to": recipient_email}

    except ImportError:
        logger.warning("resend package not installed")
        return {"status": "error", "reason": "resend_not_installed"}
    except Exception as e:
        logger.error(f"Failed to send email report: {e}")
        return {"status": "error", "reason": str(e)}
