"""Windows low-memory safe launcher for RVC train.train (sets DataLoader num_workers=0)."""

from __future__ import annotations

import runpy
import sys


def main() -> None:
    import torch.utils.data as tud

    orig_loader = tud.DataLoader

    class SafeSingleProcessDataLoader(orig_loader):
        def __init__(self, *args, **kwargs):
            kwargs["num_workers"] = 0
            kwargs["persistent_workers"] = False
            kwargs.pop("prefetch_factor", None)
            super().__init__(*args, **kwargs)

    tud.DataLoader = SafeSingleProcessDataLoader

    # Skip heavy matplotlib spectrogram rendering during TensorBoard logging on low-RAM hosts
    import numpy as np
    import train.utils as rvc_utils

    rvc_utils.plot_spectrogram_to_numpy = lambda *_args, **_kwargs: np.zeros((2, 2, 3), dtype=np.uint8)
    rvc_utils.plot_alignment_to_numpy = lambda *_args, **_kwargs: np.zeros((2, 2, 3), dtype=np.uint8)

    sys.argv = ["train/train.py", *sys.argv[1:]]
    runpy.run_module("train.train", run_name="__main__")


if __name__ == "__main__":
    main()
