"""
train.py: ChordCNN training script, designed for Google Colab (GPU).

Quick-start in Colab:
─────────────────────────────────────────────────────────────────────
# 1. Mount Drive and clone repo
from google.colab import drive
drive.mount('/content/drive')
!git clone https://github.com/yourusername/fretly /content/fretly
%cd /content/fretly

# 2. Install deps
!pip install -q torch librosa numpy

# 3. Put the billboard/ folder in your Drive, then set the path:
BILLBOARD_DIR = "/content/drive/MyDrive/billboard"

# 4. Run training
!python cnn/train.py --data_dir $BILLBOARD_DIR --epochs 50 --save_dir /content/drive/MyDrive/fretly_checkpoints
─────────────────────────────────────────────────────────────────────
"""

import os
import argparse
import time

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from dataset import BillboardDataset, WINDOW_FRAMES
from model import ChordCNN, N_CLASSES, save_model


# ---------------------------------------------------------------------------
# CLI args
# ---------------------------------------------------------------------------

def parse_args():
    p = argparse.ArgumentParser(description="Train Fretly ChordCNN")
    p.add_argument("--data_dir",  required=True,  help="Path to billboard/ root dir")
    p.add_argument("--save_dir",  default="./checkpoints", help="Where to save .pt files")
    p.add_argument("--epochs",    type=int, default=50)
    p.add_argument("--batch_size",type=int, default=256)
    p.add_argument("--lr",        type=float, default=1e-3)
    p.add_argument("--patience",  type=int, default=8, help="Early stopping patience")
    p.add_argument("--resume",    default=None, help="Path to checkpoint to resume from")
    return p.parse_args()


# ---------------------------------------------------------------------------
# Training loop
# ---------------------------------------------------------------------------

def train(args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")
    os.makedirs(args.save_dir, exist_ok=True)

    # ── Datasets ──────────────────────────────────────────────────────────
    train_ds = BillboardDataset(args.data_dir, split="train", augment=True)
    val_ds   = BillboardDataset(args.data_dir, split="val",   augment=False)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size,
                               shuffle=True,  num_workers=2, pin_memory=True)
    val_loader   = DataLoader(val_ds,   batch_size=args.batch_size,
                               shuffle=False, num_workers=2, pin_memory=True)

    # ── Model ─────────────────────────────────────────────────────────────
    model = ChordCNN(n_classes=N_CLASSES, window_frames=WINDOW_FRAMES).to(device)

    start_epoch = 0
    best_val_acc = 0.0

    if args.resume:
        ckpt = torch.load(args.resume, map_location=device)
        model.load_state_dict(ckpt["model_state_dict"])
        start_epoch  = ckpt["epoch"] + 1
        best_val_acc = ckpt["val_acc"]
        print(f"Resumed from epoch {ckpt['epoch']}, val_acc={best_val_acc:.3f}")

    # ── Loss + optimiser ─────────────────────────────────────────────────
    # Class weights: no-chord is over-represented in most songs → down-weight it
    weights = torch.ones(N_CLASSES, device=device)
    weights[0] = 0.3  # index 0 = N (no-chord)
    criterion = nn.NLLLoss(weight=weights)

    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="max", factor=0.5, patience=3, verbose=True
    )

    # ── Loop ─────────────────────────────────────────────────────────────
    patience_counter = 0

    for epoch in range(start_epoch, args.epochs):
        t0 = time.time()

        train_loss, train_acc = _run_epoch(
            model, train_loader, criterion, optimizer, device, train=True
        )
        val_loss, val_acc = _run_epoch(
            model, val_loader, criterion, None, device, train=False
        )

        scheduler.step(val_acc)
        elapsed = time.time() - t0

        print(
            f"Epoch {epoch+1:3d}/{args.epochs}  "
            f"train_loss={train_loss:.4f}  train_acc={train_acc:.3f}  "
            f"val_loss={val_loss:.4f}  val_acc={val_acc:.3f}  "
            f"({elapsed:.1f}s)"
        )

        # Save best
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            patience_counter = 0
            save_model(model, os.path.join(args.save_dir, "best.pt"), epoch, val_acc)
        else:
            patience_counter += 1

        # Always save latest
        save_model(model, os.path.join(args.save_dir, "latest.pt"), epoch, val_acc)

        # Early stopping
        if patience_counter >= args.patience:
            print(f"Early stopping: no improvement for {args.patience} epochs.")
            break

    print(f"\nTraining complete. Best val_acc: {best_val_acc:.3f}")
    print(f"Best model saved to: {os.path.join(args.save_dir, 'best.pt')}")

    # Final test-set evaluation
    test_ds     = BillboardDataset(args.data_dir, split="test", augment=False)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False, num_workers=2)
    best_ckpt   = torch.load(os.path.join(args.save_dir, "best.pt"), map_location=device)
    model.load_state_dict(best_ckpt["model_state_dict"])
    _, test_acc = _run_epoch(model, test_loader, criterion, None, device, train=False)
    print(f"Test accuracy (best model): {test_acc:.3f}")


# ---------------------------------------------------------------------------
# Single epoch helper
# ---------------------------------------------------------------------------

def _run_epoch(model, loader, criterion, optimizer, device, train: bool):
    model.train(train)
    total_loss = 0.0
    correct = 0
    total   = 0

    with torch.set_grad_enabled(train):
        for x, y in loader:
            x, y = x.to(device), y.to(device)

            logits = model(x)
            loss   = criterion(logits, y)

            if train:
                optimizer.zero_grad()
                loss.backward()
                # Gradient clipping prevents exploding gradients on imbalanced batches
                nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
                optimizer.step()

            total_loss += loss.item() * len(y)
            preds = logits.argmax(dim=1)
            correct += (preds == y).sum().item()
            total   += len(y)

    return total_loss / total, correct / total


# ---------------------------------------------------------------------------
# Evaluation: per-class breakdown  (run after training to analyse errors)
# ---------------------------------------------------------------------------

def evaluate_per_class(checkpoint_path: str, data_dir: str):
    """Print per-chord accuracy. Useful for identifying weak chord types."""
    from model import IDX_TO_CHORD

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model  = ChordCNN().to(device)
    ckpt   = torch.load(checkpoint_path, map_location=device)
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    test_ds     = BillboardDataset(data_dir, split="test")
    test_loader = DataLoader(test_ds, batch_size=256, shuffle=False)

    class_correct = np.zeros(N_CLASSES)
    class_total   = np.zeros(N_CLASSES)

    with torch.no_grad():
        for x, y in test_loader:
            preds = model(x.to(device)).argmax(dim=1).cpu()
            for pred, label in zip(preds, y):
                class_total[label] += 1
                if pred == label:
                    class_correct[label] += 1

    print("\nPer-class accuracy:")
    for i in range(N_CLASSES):
        if class_total[i] > 0:
            acc = class_correct[i] / class_total[i]
            print(f"  {IDX_TO_CHORD[i]:10s}  {acc:.3f}  ({int(class_total[i])} samples)")


if __name__ == "__main__":
    args = parse_args()
    train(args)
