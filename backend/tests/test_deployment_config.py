from pathlib import Path

from fastapi.middleware.cors import CORSMiddleware

from app import config, main


ROOT = Path(__file__).resolve().parents[2]


def test_cors_does_not_enable_credentials_without_cookie_sessions():
    cors = next(item for item in main.app.user_middleware if item.cls is CORSMiddleware)
    assert cors.kwargs["allow_credentials"] is False


def test_production_requires_explicit_allowed_hosts(monkeypatch):
    monkeypatch.setattr(config, "APP_ALLOWED_HOSTS", [])
    assert "APP_ALLOWED_HOSTS must contain the exact deployed host name(s)." in config.validate_production_config()


def test_user_token_map_requires_unique_high_entropy_values(monkeypatch):
    token_map, valid = config._parse_user_tokens('{"alice":"' + "a" * 40 + '","bob":"' + "b" * 40 + '"}')
    assert valid and set(token_map) == {"alice", "bob"}
    duplicate_map, duplicate_valid = config._parse_user_tokens('{"alice":"' + "a" * 40 + '","bob":"' + "a" * 40 + '"}')
    short_map, short_valid = config._parse_user_tokens('{"alice":"short"}')
    assert duplicate_map == {} and not duplicate_valid
    assert short_map == {} and not short_valid
    monkeypatch.setattr(config, "APP_ALLOWED_HOSTS", ["*"])
    assert "APP_ALLOWED_HOSTS must contain the exact deployed host name(s)." in config.validate_production_config()


def test_nginx_deployment_has_tls_redirect_and_api_rate_limit():
    http_site = (ROOT / "deployment/ec2/project-k-http.conf").read_text(encoding="utf-8")
    tls_site = (ROOT / "deployment/ec2/project-k-https.conf.template").read_text(encoding="utf-8")
    rate_zone = (ROOT / "deployment/ec2/project-k-rate-limit.conf").read_text(encoding="utf-8")
    installer = (ROOT / "deployment/ec2/install_dependencies.sh").read_text(encoding="utf-8")
    assert "location /.well-known/acme-challenge/" in http_site
    assert "location /api/ { return 444; }" in http_site
    assert "return 444" in http_site
    assert "proxy_pass" not in http_site
    assert "limit_req zone=project_k_api burst=10 nodelay" in tls_site
    assert "rate=30r/m" in rate_zone
    assert "return 301 https://$host$request_uri" in tls_site
    assert "ssl_protocols TLSv1.2 TLSv1.3" in tls_site
    assert "project-k-rate-limit.conf" in installer
