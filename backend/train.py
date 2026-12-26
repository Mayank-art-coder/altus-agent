"""Trains the planner from random weights on the local CPU."""
import argparse
import json
import os
import random
import time

import torch
from torch.nn.functional import cross_entropy

from app.config import DATA_DIR, MODEL_DIR, MODEL_PATH
from app.nlu import CLS, HEADS, PAD, UNK, PlannerNet, encode, labels_from_plan, tokenize


def load_jsonl(name):
    return [json.loads(line) for line in (DATA_DIR / name).read_text().splitlines()]


def pad(seqs):
    width = max(map(len, seqs))
    return torch.tensor([s + [PAD] * (width - len(s)) for s in seqs])


def prepare(rows, vocab):
    out = []
    for r in rows:
        labels = labels_from_plan(json.loads(r["plan"]))
        out.append((encode(r["instruction"], vocab), [HEADS[k].index(labels[k]) for k in HEADS]))
    return out


def loss_and_accuracy(model, batch):
    logits = model(pad([ids for ids, _ in batch]))
    target = torch.tensor([y for _, y in batch])
    loss = sum(cross_entropy(logits[k], target[:, i]) for i, k in enumerate(HEADS))
    correct = torch.stack([logits[k].argmax(1) == target[:, i] for i, k in enumerate(HEADS)]).all(0)
    return loss, correct.float().mean().item()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch-size", type=int, default=64)
    args = ap.parse_args()
    torch.manual_seed(0)
    random.seed(0)
    torch.set_num_threads(int(os.getenv("THREADS", "4")))

    rows = load_jsonl("train.jsonl")
    words = sorted({w for r in rows for w in tokenize(r["instruction"])})
    vocab = {w: i + 3 for i, w in enumerate(words)}  # 0 pad, 1 unknown, 2 sentence start
    train, val = prepare(rows, vocab), prepare(load_jsonl("val.jsonl"), vocab)

    model = PlannerNet(len(vocab) + 3)
    print(f"Parameters: {sum(p.numel() for p in model.parameters()):,}")
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=0.01)
    steps = args.epochs * ((len(train) + args.batch_size - 1) // args.batch_size)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=2e-3, total_steps=steps)

    log, start = [], time.time()
    for epoch in range(args.epochs):
        model.train()
        random.shuffle(train)
        total = 0.0
        for i in range(0, len(train), args.batch_size):
            # hide 10% of words so the model also copes with words it has never seen
            batch = [([t if t == CLS or random.random() > 0.1 else UNK for t in ids], y)
                     for ids, y in train[i:i + args.batch_size]]
            loss, _ = loss_and_accuracy(model, batch)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            total += loss.item() * len(batch)
        model.eval()
        with torch.no_grad():
            val_loss, val_acc = loss_and_accuracy(model, val)
        entry = {"epoch": epoch + 1, "train_loss": round(total / len(train), 4),
                 "val_loss": round(val_loss.item(), 4), "val_accuracy": round(val_acc, 4),
                 "seconds_elapsed": round(time.time() - start, 1)}
        log.append(entry)
        print(entry, flush=True)

    MODEL_DIR.mkdir(exist_ok=True)
    torch.save({"vocab": vocab, "weights": model.state_dict()}, MODEL_PATH)
    (MODEL_DIR / "training_log.json").write_text(json.dumps(log, indent=2))
    print(f"Done in {(time.time() - start) / 60:.1f} min. Model saved to {MODEL_PATH}")


if __name__ == "__main__":
    main()
