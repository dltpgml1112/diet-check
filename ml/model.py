"""문구 분류기. 사전학습 인코더 위에 한 층을 얹고 직접 짠 반복문으로 학습한다."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

import numpy as np
import torch
from sklearn.metrics import f1_score
from torch import nn
from transformers import AutoModel, AutoTokenizer

from common import LABELS

BASE = "monologg/koelectra-small-v3-discriminator"
MAX_LENGTH = 48


class PhraseClassifier(nn.Module):
    def __init__(self, base: str = BASE, dropout: float = 0.2):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base)
        self.dropout = nn.Dropout(dropout)
        self.head = nn.Linear(self.encoder.config.hidden_size, len(LABELS))

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor, **_: torch.Tensor) -> torch.Tensor:
        hidden = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        # 짧은 문구라 첫 토큰보다 전체 평균이 안정적이다.
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        pooled = (hidden * mask).sum(1) / mask.sum(1)
        return self.head(self.dropout(pooled))


@dataclass
class Settings:
    seed: int = 1
    epochs: int = 12
    batch: int = 16
    encoder_lr: float = 5e-5
    head_lr: float = 1e-3
    weight_decay: float = 0.01
    warmup: float = 0.1
    patience: int = 4


@dataclass
class Trained:
    model: PhraseClassifier
    tokenizer: object
    history: list[dict] = field(default_factory=list)

    @torch.inference_mode()
    def predict(self, texts: list[str], batch: int = 32) -> list[str]:
        self.model.eval()
        out: list[str] = []
        for start in range(0, len(texts), batch):
            logits = self.model(**encode(self.tokenizer, texts[start : start + batch]))
            out += [LABELS[i] for i in logits.argmax(-1).tolist()]
        return out


def encode(tokenizer, texts: list[str]) -> dict[str, torch.Tensor]:
    return tokenizer(texts, padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt")


def fit(train: list[dict], dev: list[dict], settings: Settings) -> Trained:
    random.seed(settings.seed)
    np.random.seed(settings.seed)
    torch.manual_seed(settings.seed)

    tokenizer = AutoTokenizer.from_pretrained(BASE)
    model = PhraseClassifier()
    target = torch.tensor([LABELS.index(r["label"]) for r in train])
    counts = torch.bincount(target, minlength=len(LABELS)).float()
    loss_of = nn.CrossEntropyLoss(weight=counts.sum() / (len(LABELS) * counts), label_smoothing=0.05)
    optimizer = torch.optim.AdamW(
        [
            {"params": model.encoder.parameters(), "lr": settings.encoder_lr},
            {"params": model.head.parameters(), "lr": settings.head_lr},
        ],
        weight_decay=settings.weight_decay,
    )
    per_epoch = -(-len(train) // settings.batch)
    total = per_epoch * settings.epochs
    warm = max(1, round(total * settings.warmup))
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda step: min((step + 1) / warm, max(0.0, (total - step) / max(1, total - warm)))
    )

    trained = Trained(model, tokenizer)
    best, best_state, waited = -1.0, None, 0
    for epoch in range(1, settings.epochs + 1):
        started = time.perf_counter()
        model.train()
        order = torch.randperm(len(train)).tolist()
        losses = []
        for start in range(0, len(order), settings.batch):
            picked = order[start : start + settings.batch]
            loss = loss_of(model(**encode(tokenizer, [train[i]["text"] for i in picked])), target[picked])
            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            losses.append(loss.item())
        score = macro_f1([r["label"] for r in dev], trained.predict([r["text"] for r in dev]))
        trained.history.append(
            {
                "epoch": epoch,
                "loss": round(float(np.mean(losses)), 4),
                "dev_macro_f1": round(score, 4),
                "seconds": round(time.perf_counter() - started, 1),
            }
        )
        print(f"seed {settings.seed}", trained.history[-1], flush=True)
        if score > best:
            best, waited = score, 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            waited += 1
            if waited >= settings.patience:
                break
    model.load_state_dict(best_state)
    return trained


def macro_f1(gold: list[str], predicted: list[str]) -> float:
    """시험 세트에 있는 유형만 센다. 없는 유형을 0 으로 세면 세트마다 값이 달라진다."""
    present = sorted(set(gold))
    return float(f1_score(gold, predicted, labels=present, average="macro", zero_division=0))
