"""Pinned Hassaku LCM Q8 checkpoint for local image generation."""
from pathlib import Path

from aurora_model import GGUF, ModelError


MODEL = Path.home() / ".local/share/aurora/models/hassakuHentaiModel_v13-LCM.q8_0.gguf"
REVISION = "dee21bae6ec0886f18244e9562e74a17a8d03bf5"
URL = f"https://huggingface.co/mzwing/Hassaku-LCM-GGUF/resolve/{REVISION}/{MODEL.name}"
# From the Git LFS pointer for this revision, not the Xet hash.
SHA256 = "fce8a6203550cd353089cd1615aa79f8cce5763862618106a6dff7fdbf002636"
SIZE = 1_763_576_096


def _hassaku():
    return GGUF("Hassaku LCM", MODEL, URL, SIZE, SHA256, "aurora draw setup")


def ready():
    return _hassaku().ready()


def verify():
    return _hassaku().verify()


def install(progress=lambda percent, message: None):
    return _hassaku().install(progress)
