from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from pathlib import Path

import yaml

_DEFAULT_SPACE_PATH = Path(__file__).resolve().parent.parent / "configs" / "space.yaml"


@dataclass(frozen=True)
class Config:
    trigger: str
    trend: str
    vol: str
    session: str
    tf: str
    sl: float
    tp: float

    @property
    def id(self) -> str:
        return (
            f"{self.trigger}|{self.trend}|{self.vol}|"
            f"{self.session}|{self.tf}|{self.sl}|{self.tp}"
        )


def _is_excluded(cfg: Config, exclusions: list[dict]) -> bool:
    for rule in exclusions:
        if rule.get("trigger") != cfg.trigger:
            continue
        if "sessions" in rule and cfg.session in rule["sessions"]:
            return True
        if "trends" in rule and cfg.trend in rule["trends"]:
            return True
    return False


def all_configs(path: Path | None = None) -> list[Config]:
    cfg_path = _DEFAULT_SPACE_PATH if path is None else Path(path)
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Space config not found: {cfg_path}")

    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("space.yaml must contain a YAML mapping.")

    exclusions = data.get("exclusions", [])
    configs: list[Config] = []

    for trig, tr, vol, sess, tf, sl, tp in product(
        data["triggers"],
        data["trends"],
        data["vols"],
        data["sessions"],
        data["tfs"],
        data["sls"],
        data["tps"],
    ):
        cfg = Config(
            trigger=str(trig),
            trend=str(tr),
            vol=str(vol),
            session=str(sess),
            tf=str(tf),
            sl=float(sl),
            tp=float(tp),
        )
        if not _is_excluded(cfg, exclusions):
            configs.append(cfg)

    return configs
