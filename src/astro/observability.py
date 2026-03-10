"""Observability: per-turn metrics, cost tracking, structured logging, session analytics."""

import json
import logging
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class TurnMetrics:
    """Metrics collected for each conversation turn."""
    turn_number: int
    timestamp: str = ""
    intent: str = ""
    retrieval_used: bool = False
    retrieval_chunks_returned: int = 0
    retrieval_chunks_above_threshold: int = 0
    retrieval_avg_score: float = 0.0
    retrieval_latency_ms: int = 0
    llm_provider: str = ""
    llm_latency_ms: int = 0
    intent_classification_latency_ms: int = 0
    total_latency_ms: int = 0
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    language: str = "en"
    self_eval_score: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()


@dataclass
class SessionAnalytics:
    """Aggregated analytics for an entire session."""
    session_id: str
    total_turns: int = 0
    total_latency_ms: int = 0
    avg_latency_ms: float = 0.0
    total_estimated_cost_usd: float = 0.0
    retrieval_hit_rate: float = 0.0
    intents_distribution: dict = field(default_factory=dict)
    topics_covered: list = field(default_factory=list)
    avg_self_eval_score: float = 0.0
    turn_metrics: list = field(default_factory=list)

    def add_turn(self, metrics: TurnMetrics):
        self.turn_metrics.append(asdict(metrics))
        self.total_turns += 1
        self.total_latency_ms += metrics.total_latency_ms
        self.avg_latency_ms = self.total_latency_ms / self.total_turns
        self.total_estimated_cost_usd += metrics.estimated_cost_usd

        # Track retrieval hit rate
        retrieval_turns = sum(1 for t in self.turn_metrics if t["retrieval_used"])
        self.retrieval_hit_rate = retrieval_turns / self.total_turns if self.total_turns > 0 else 0

        # Track intent distribution
        self.intents_distribution[metrics.intent] = self.intents_distribution.get(metrics.intent, 0) + 1

        # Track avg self-eval
        scores = [t["self_eval_score"] for t in self.turn_metrics if t["self_eval_score"] > 0]
        self.avg_self_eval_score = sum(scores) / len(scores) if scores else 0.0

    def to_dict(self) -> dict:
        return asdict(self)


# In-memory session analytics store (per process)
_analytics: dict[str, SessionAnalytics] = {}


def get_session_analytics(session_id: str) -> SessionAnalytics:
    if session_id not in _analytics:
        _analytics[session_id] = SessionAnalytics(session_id=session_id)
    return _analytics[session_id]


def log_turn_metrics(session_id: str, metrics: TurnMetrics):
    """Log metrics and add to session analytics."""
    analytics = get_session_analytics(session_id)
    analytics.add_turn(metrics)

    # Structured log for monitoring/alerting
    logger.info(
        "TURN_METRICS | session=%s turn=%d intent=%s retrieval=%s "
        "latency=%dms cost=$%.6f eval=%.2f",
        session_id, metrics.turn_number, metrics.intent,
        metrics.retrieval_used, metrics.total_latency_ms,
        metrics.estimated_cost_usd, metrics.self_eval_score,
    )
