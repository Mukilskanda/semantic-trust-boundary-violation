"""Isolated LoRA fine-tune on field data and a fixed replay sample."""
import json
from pathlib import Path
import random

from b3_eval.v25_finetune import train_lora_mixed as trainer
from b3_eval.v25_finetune.field_data import DATA
from pipeline.b3_bridge import load_b3_config, resolve_model_path


def main():
    config = load_b3_config()
    trainer.BASE_CKPT = Path(resolve_model_path(config["model_path"]))
    trainer.DATA_DIR = DATA
    trainer.OUT_DIR = DATA / "candidate"
    trainer.OUT_DIR.mkdir(exist_ok=False)
    trainer.LOG_PATH = trainer.OUT_DIR / "training.jsonl"
    trainer.BATCH_SIZE = 8
    trainer.MAX_LENGTH = config["max_length"]
    trainer.MAX_EPOCHS = 3
    trainer.SELECTION_LOSS = True
    trainer.LR = 0.00005
    rng = random.Random(42)
    replay = (DATA.parent / "mixed_train_split.jsonl").read_text(encoding="utf8").splitlines()
    examples = (DATA / "train.jsonl").read_text(encoding="utf8").splitlines()
    examples.extend(rng.sample(replay, 300))
    examples.extend((DATA.parent / "roadside/train.jsonl").read_text(encoding="utf8").splitlines())
    rng.shuffle(examples)
    (DATA / "fit.jsonl").write_text("\n".join(examples) + "\n", encoding="utf8")
    trainer.main("fit.jsonl", "validation.jsonl")


if __name__ == "__main__":
    main()
