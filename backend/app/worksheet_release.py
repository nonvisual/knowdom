"""Pass only the selected remote worksheet configuration to the isolated worker."""

from collections.abc import Mapping

from app.services.llm.remote_vision import RemoteVisionAdapter


def remote_worker(env: Mapping[str, str]) -> dict[str, str]:
    if env.get("KNOWDOM_VISION_PROVIDER") != "remote":
        raise ValueError("F-027-release requires KNOWDOM_VISION_PROVIDER=local or remote; no fake fallback.")
    if env.get("KNOWDOM_ALLOW_PAID_WORKSHEET_PROOF") != "1":
        raise ValueError("Authorize this synthetic run with KNOWDOM_ALLOW_PAID_WORKSHEET_PROOF=1.")
    config = {
        key: env[key] for key in (
            "KNOWDOM_VISION_PROVIDER", "KNOWDOM_REMOTE_VISION_ENDPOINT", "KNOWDOM_REMOTE_VISION_MODEL",
            "KNOWDOM_REMOTE_VISION_TIMEOUT_SECONDS", "KNOWDOM_REMOTE_VISION_MAX_COMPLETION_TOKENS",
        ) if key in env
    }
    # Never let a user-selected credential variable overwrite PATH, DB or worker controls.
    config["KNOWDOM_REMOTE_VISION_SECRET_REF"] = "WORKSHEET_PROOF_KEY"
    config["WORKSHEET_PROOF_KEY"] = env.get(env.get("KNOWDOM_REMOTE_VISION_SECRET_REF", ""), "")
    RemoteVisionAdapter(config)
    print(f"Remote production reader: {config['KNOWDOM_REMOTE_VISION_MODEL']}", flush=True)
    return config
