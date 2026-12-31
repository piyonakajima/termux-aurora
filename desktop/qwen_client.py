"""Nonblocking Qwen window client."""
from prompt_client import PromptClient


class QwenClient(PromptClient):
    def __init__(self):
        super().__init__("qwen", 3072)
