"""Run an isolated development experiment using the mixed checkpoint."""

from pathlib import Path

from b3_eval.v25_finetune import train_lora_mixed as trainer
from b3_eval.v25_finetune.urgent_scenes import prepare


def main():
    data = Path(__file__).with_name("data") / "urgent"
    prepare(data)
    trainer.BASE_CKPT = trainer.BASE_CKPT.with_name("semantic_gate_v3_mixed_lora_merged")
    weights = trainer.BASE_CKPT / "model.safetensors"
    if weights.stat().st_size < 1024:
        raise RuntimeError("Mixed checkpoint weights are missing")
    trainer.DATA_DIR = data
    trainer.OUT_DIR = data / "candidate"
    trainer.OUT_DIR.mkdir(exist_ok=False)
    trainer.LOG_PATH = trainer.OUT_DIR / "training.jsonl"
    trainer.BATCH_SIZE = 4
    trainer.MAX_EPOCHS = 2
    trainer.main("train_split.jsonl", "validation_split.jsonl")


if __name__ == "__main__":
    main()
