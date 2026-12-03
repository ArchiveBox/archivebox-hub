"""Exercise the CLI against installed plugins and the real Compose parser."""

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def generate(tmp_path, **settings):
    shutil.copytree(ROOT / "etc", tmp_path / "etc", dirs_exist_ok=True)
    env = {
        **os.environ,
        "HUB_ROOT": str(tmp_path),
        "HUB_BASE_URL": "https://hub.archivebox.io",
        "HUB_PLUGINS_ENABLED": "",
        "HUB_SERVICE_URLS": "{}",
        **settings,
    }
    result = subprocess.run(
        [sys.executable, "-m", "archivebox_hub.cli", "generate"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result


def test_default_services_and_url_changes_preserve_state(tmp_path):
    result = generate(tmp_path)
    assert result.returncode == 0, result.stderr
    endpoints = json.loads(result.stdout)
    assert {e["plugin"] for e in endpoints} == {"favicon", "gatus", "tlsnotary"}
    state = tmp_path / "data/plugins/gatus/hub/data/history"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("persisted service history\n")
    result = generate(
        tmp_path,
        HUB_BASE_URL="https://archivebox.hub.sweeting.me",
        HUB_SERVICE_URLS='{"tlsnotary":"https://tlsnotary.sweeting.me"}',
    )
    assert result.returncode == 0, result.stderr
    assert state.read_text() == "persisted service history\n"
    html = (tmp_path / "data/static/index.html").read_text()
    assert "https://archivebox.hub.sweeting.me:5780" in html
    assert "https://tlsnotary.sweeting.me" in html
    assert "https://hub.archivebox.io" not in html
    assert (
        '<iframe title="Service status" src="https://archivebox.hub.sweeting.me:5780"'
        in html
    )
    checks = yaml.safe_load((tmp_path / "data/gatus/config.yaml").read_text())
    assert {e["url"] for e in checks["endpoints"]} == {
        e["url"] for e in json.loads(result.stdout)
    }
    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(tmp_path / "data/compose.json"),
            "config",
            "--quiet",
        ],
        check=True,
    )
    config = json.loads((tmp_path / "data/compose.json").read_text())
    assert config["services"]["verifier"]["ulimits"]["core"] == {"soft": 0, "hard": 0}
    assert config["networks"]["private"]["internal"] is True
    assert set(config["services"]["verifier"]["networks"]) == {"private"}


def test_optional_services_share_private_proxy_without_public_bind(tmp_path):
    result = generate(
        tmp_path,
        HUB_PLUGINS_ENABLED="gatus,tlsnotary,favicon,proxy,tailscale,localai,search_backend_sonic",
        LOCALAI_API_KEY=secrets.token_hex(24),
        SONIC_CHANNEL__AUTH_PASSWORD=secrets.token_hex(24),
    )
    assert result.returncode == 0, result.stderr
    subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(tmp_path / "data/compose.json"),
            "config",
            "--quiet",
        ],
        check=True,
    )
    config = json.loads((tmp_path / "data/compose.json").read_text())
    assert config["services"]["proxy"]["ports"][0]["host_ip"] == "127.0.0.1"
    assert "proxy-wireguard" in config["services"]
    assert "ports" not in config["services"]["tailscale"]
    assert "ports" not in config["services"]["localai"]
    assert (
        next(e for e in json.loads(result.stdout) if e["plugin"] == "proxy")["url"]
        == "http://archivebox-hub:5785"
    )
    assert (tmp_path / "data/compose.json").stat().st_mode & 0o777 == 0o600


def test_wireguard_udp_listener_and_advertised_endpoint(tmp_path):
    result = generate(
        tmp_path,
        HUB_PLUGINS_ENABLED="proxy,tailscale",
        PROXY_WIREGUARD_ENDPOINT="vpn.archivebox.io:5787",
    )
    assert result.returncode == 0, result.stderr
    config = json.loads((tmp_path / "data/compose.json").read_text())
    wireguard = config["services"]["proxy-wireguard"]
    assert wireguard["ports"][0]["protocol"] == "udp"
    assert wireguard["ports"][0]["published"] == "5787"
    assert "vpn.archivebox.io:5787" in wireguard["command"]
    endpoints = {e["name"]: e for e in json.loads(result.stdout)}
    assert endpoints["proxy-wireguard"]["url"] == "wireguard://vpn.archivebox.io:5787"
    assert endpoints["proxy"]["url"] == "http://archivebox-hub:5785"
    assert (
        "wireguard://vpn.archivebox.io:5787"
        in (tmp_path / "data/static/index.html").read_text()
    )
    assert "5787" not in (tmp_path / "data/nginx/default.conf").read_text()
    checks = yaml.safe_load((tmp_path / "data/gatus/config.yaml").read_text())
    assert not any("WireGuard" in check["name"] for check in checks["endpoints"])


@pytest.mark.parametrize(
    "settings,error",
    [
        ({"HUB_BASE_URL": "https://hub.archivebox.io/path"}, "without a path or port"),
        ({"HUB_PLUGINS_ENABLED": "absent-plugin"}, "Unknown hub plugins"),
        ({"HUB_PLUGINS_ENABLED": "tailscale"}, "requires the proxy plugin"),
        (
            {"HUB_PLUGINS_ENABLED": "localai", "LOCALAI_API_KEY": ""},
            "Set LOCALAI_API_KEY",
        ),
    ],
)
def test_invalid_configuration_fails_before_startup(tmp_path, settings, error):
    result = generate(tmp_path, **settings)
    assert result.returncode != 0
    assert error in result.stderr


def test_domains_keep_port_routes_and_valid_nginx(tmp_path):
    result = generate(
        tmp_path,
        HUB_SERVICE_URLS='{"tlsnotary":"https://tlsnotary.archivebox.io","favicon":"https://favicon.archivebox.io"}',
    )
    assert result.returncode == 0, result.stderr
    config = (tmp_path / "data/nginx/default.conf").read_text()
    assert "listen 5781;" in config
    assert "server_name tlsnotary.archivebox.io;" in config
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{tmp_path}/data/nginx:/etc/nginx/conf.d:ro",
            "nginx:1.28-alpine",
            "nginx",
            "-t",
        ],
        check=True,
    )


def test_explicit_plugin_selection_skips_other_deployments(tmp_path):
    result = generate(
        tmp_path,
        HUB_PLUGINS_ENABLED=" favicon, gatus ",
        LOCALAI_API_KEY="",
        SONIC_CHANNEL__AUTH_PASSWORD="",
    )
    assert result.returncode == 0, result.stderr
    assert {e["plugin"] for e in json.loads(result.stdout)} == {"favicon", "gatus"}
    services = json.loads((tmp_path / "data/compose.json").read_text())["services"]
    assert set(services) == {"besticon", "favicon", "gatus"}


@pytest.mark.parametrize("old_name", ["HUB_PROFILES", "HUB_PLUGINS"])
def test_replaced_selection_settings_fail_with_migration_message(tmp_path, old_name):
    result = generate(tmp_path, **{old_name: "proxy"})
    assert result.returncode != 0
    assert "HUB_PLUGINS_ENABLED" in result.stderr
