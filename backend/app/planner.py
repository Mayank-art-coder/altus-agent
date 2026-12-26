"""Loads the locally trained model and turns an instruction into a plan."""
import os

import torch

from app.config import MODEL_PATH
from app.nlu import HEADS, PlannerNet, build_plan, encode
from app.prompt import encode_plan


class Planner:
    def __init__(self, trained: bool = True):
        self.trained = trained
        self.model = self.vocab = self.error = None

    @property
    def ready(self) -> bool:
        return self.model is not None

    def load(self) -> None:
        try:
            torch.set_num_threads(int(os.getenv("THREADS", "4")))
            if not MODEL_PATH.exists():
                raise FileNotFoundError("No trained model found. Run: python train.py")
            saved = torch.load(MODEL_PATH, weights_only=True)
            self.vocab = saved["vocab"]
            model = PlannerNet(len(self.vocab) + 3)
            if self.trained:  # evaluate.py also scores the untrained network
                model.load_state_dict(saved["weights"])
            self.model = model.eval()
        except Exception as exc:  # surfaced through /api/agent/status
            self.error = str(exc)

    def generate(self, instruction: str) -> str:
        if not self.ready:
            raise RuntimeError(self.error or "Model is not loaded")
        with torch.no_grad():
            logits = self.model(torch.tensor([encode(instruction, self.vocab)]))
        choice = {k: HEADS[k][int(logits[k].argmax())] for k in HEADS}
        return encode_plan(build_plan(choice, instruction))
