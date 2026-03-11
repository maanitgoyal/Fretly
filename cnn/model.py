"""
model.py: Chord Recognition CNN.

Architecture:
  Input  : (B, 1, 12, WINDOW_FRAMES)   -- 1-channel chromagram window
  Block 1: Conv2d(1→32,  3×3) + BN + ReLU + MaxPool(2×2)
  Block 2: Conv2d(32→64, 3×3) + BN + ReLU + MaxPool(2×2)
  Block 3: Conv2d(64→128,3×3) + BN + ReLU + AdaptiveAvgPool
  Head   : Flatten → FC(256) + Dropout(0.4) → FC(N_CLASSES) → LogSoftmax

25-class vocabulary: N (no chord), C:maj … B:maj, C:min … B:min
"""

import torch
import torch.nn as nn

# ---------------------------------------------------------------------------
# Chord vocabulary
# ---------------------------------------------------------------------------
ROOT_NOTES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
QUALITIES  = ['maj', 'min']

# Index 0 = no-chord; indices 1-24 = C:maj, C:min, C#:maj, C#:min, …
CHORD_CLASSES = ['N'] + [f"{r}:{q}" for r in ROOT_NOTES for q in QUALITIES]
N_CLASSES     = len(CHORD_CLASSES)   # 25

IDX_TO_CHORD = {i: c for i, c in enumerate(CHORD_CLASSES)}
CHORD_TO_IDX = {c: i for i, c in enumerate(CHORD_CLASSES)}


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class ChordCNN(nn.Module):
    """
    Lightweight CNN that classifies a single chroma window into one of
    N_CLASSES chord categories.

    Input shape : (batch, 1, 12, window_frames)
    Output shape: (batch, N_CLASSES)  -- log-probabilities
    """

    def __init__(self, n_classes: int = N_CLASSES, window_frames: int = 43):
        super().__init__()
        self.window_frames = window_frames

        self.block1 = _conv_block(1,   32, kernel=(3, 3), pool=(1, 2))
        self.block2 = _conv_block(32,  64, kernel=(3, 3), pool=(1, 2))
        self.block3 = _conv_block(64, 128, kernel=(3, 3), pool=None)

        # Collapse spatial dims regardless of input length
        self.pool = nn.AdaptiveAvgPool2d((1, 1))

        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(128, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(0.4),
            nn.Linear(256, n_classes),
            nn.LogSoftmax(dim=1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.block1(x)
        x = self.block2(x)
        x = self.block3(x)
        x = self.pool(x)
        return self.classifier(x)


def _conv_block(
    in_ch: int,
    out_ch: int,
    kernel: tuple,
    pool: tuple | None,
) -> nn.Sequential:
    layers: list[nn.Module] = [
        nn.Conv2d(in_ch, out_ch, kernel_size=kernel, padding=(kernel[0]//2, kernel[1]//2)),
        nn.BatchNorm2d(out_ch),
        nn.ReLU(inplace=True),
    ]
    if pool:
        layers.append(nn.MaxPool2d(kernel_size=pool))
    return nn.Sequential(*layers)


# ---------------------------------------------------------------------------
# Convenience helpers
# ---------------------------------------------------------------------------

def load_model(checkpoint_path: str, device: str = "cpu") -> ChordCNN:
    """Load a saved ChordCNN from a .pt checkpoint file."""
    model = ChordCNN()
    state = torch.load(checkpoint_path, map_location=device)
    model.load_state_dict(state["model_state_dict"])
    model.eval()
    return model.to(device)


def save_model(model: ChordCNN, path: str, epoch: int, val_acc: float):
    """Save model weights + metadata to a .pt file."""
    torch.save({
        "model_state_dict": model.state_dict(),
        "epoch":   epoch,
        "val_acc": val_acc,
        "chord_classes": CHORD_CLASSES,
        "n_classes":     N_CLASSES,
    }, path)
    print(f"Saved checkpoint → {path}  (epoch {epoch}, val_acc {val_acc:.3f})")
