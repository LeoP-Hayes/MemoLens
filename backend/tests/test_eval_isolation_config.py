from pathlib import Path


def test_eval_compose_override_uses_a_separate_port_and_named_volume():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "docker-compose.eval.yml").read_text()

    assert "ports: !override" in compose
    assert "MEMOLENS_EVAL_PORT:-8001" in compose
    assert "127.0.0.1:${MEMOLENS_EVAL_PORT:-8001}:8000" in compose
    assert "MEMOLENS_EVAL_VOLUME:-memolens-eval-data" in compose
    assert "MEMOLENS_EVAL_PROXY_URL" in compose
    assert "HTTP_PROXY:" in compose
    assert "HTTPS_PROXY:" in compose
    assert "NO_PROXY:" in compose
    assert "build:" not in compose
    assert "args:" not in compose
    assert 'name: "${MEMOLENS_EVAL_VOLUME:-memolens-eval-data}"' in compose


def test_local_compose_does_not_publish_unauthenticated_api_to_the_lan():
    root = Path(__file__).resolve().parents[2]
    compose = (root / "docker-compose.yml").read_text()

    assert "127.0.0.1:${MEMOLENS_PORT:-8000}:8000" in compose
    assert '"8000:8000"' not in compose
    assert "healthcheck:" in compose
