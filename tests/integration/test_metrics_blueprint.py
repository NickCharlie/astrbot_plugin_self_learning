"""Integration tests for metrics blueprint routes."""

from types import SimpleNamespace

import pytest
from astrbot_plugin_self_learning.webui.compat import Quart

import astrbot_plugin_self_learning.webui.blueprints.metrics as metrics_module
from astrbot_plugin_self_learning.webui.blueprints.metrics import metrics_bp
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))


class DummyDatabaseManager:
    async def get_messages_statistics(self):
        return {"total_messages": 8, "filtered_messages": 4}

    async def get_style_learning_statistics(self):
        return {"approved_reviews": 2, "total_reviews": 3}

    async def get_expression_patterns_statistics(self):
        return {"total_patterns": 5}

    async def get_learning_performance_history(self, group_id):
        return [
            {"quality_score": 0.8, "success": True},
            {"quality_score": 0.4, "success": False},
        ]


class DummyCacheManager:
    def get_hit_rates(self):
        return {
            "general": {"hits": 3, "misses": 1, "hit_rate": 0.75},
            "memory": {"hits": 0, "misses": 2, "hit_rate": 0.0},
        }


@pytest.fixture
async def app(monkeypatch):
    app = Quart(__name__)
    app.config["TESTING"] = True
    app.secret_key = "test-secret-key"

    container = SimpleNamespace(
        database_manager=DummyDatabaseManager(),
        llm_adapter=None,
        progressive_learning=SimpleNamespace(learning_active={"g1": True, "g2": False}),
        perf_collector=None,
    )
    monkeypatch.setattr(metrics_module, "get_container", lambda: container)
    monkeypatch.setattr(metrics_module, "_get_cache_manager_instance", lambda: DummyCacheManager())

    app.register_blueprint(metrics_bp)
    yield app


@pytest.fixture
async def client(app):
    return app.test_client()


@pytest.mark.asyncio
async def test_metrics_api_returns_cache_hit_rates_directly(client):
    response = await client.get("/api/metrics")

    assert response.status_code == 200
    data = await response.get_json()

    assert data["cache_hit_rates"] == {
        "general": {
            "hits": 3,
            "misses": 1,
            "total_queries": 4,
            "hit_rate": 0.75,
        },
        "memory": {
            "hits": 0,
            "misses": 2,
            "total_queries": 2,
            "hit_rate": 0.0,
        },
    }
    assert data["cache_hit_summary"] == {
        "available": True,
        "total_hits": 3,
        "total_misses": 3,
        "total_queries": 6,
        "hit_rate": 0.5,
    }


@pytest.mark.asyncio
async def test_webui_dynamic_responses_disable_caching():
    import astrbot_plugin_self_learning.webui.app as app_module

    app = Quart(__name__)
    app.config["TESTING"] = True
    app.secret_key = "test-secret-key"

    @app.route("/api/test-cache")
    async def _test_cache():
        return {"ok": True}

    app_module._disable_dynamic_response_cache(app)

    client = app.test_client()
    response = await client.get("/api/test-cache")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"
    assert response.headers["Expires"] == "0"
