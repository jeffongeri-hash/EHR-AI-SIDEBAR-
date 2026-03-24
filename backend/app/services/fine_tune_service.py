"""
Fine-Tuning Service

Manages fine-tuning jobs for open-source LLMs (Llama, DeepSeek, Mistral, etc.)
using PEFT/LoRA via HuggingFace Transformers + TRL.

Features:
- LoRA / QLoRA (4-bit NF4 quantization)
- SFT (Supervised Fine-Tuning) via TRL SFTTrainer
- Dataset preparation from raw text, JSON, or JSONL
- Progress tracking via callbacks
- Export to GGUF / push to HuggingFace Hub
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from app.config import settings
from app.db.repositories import FineTuneJobRepository
from app.services.document_processor import DocumentProcessor
from app.models.schemas import (
    FineTuneJob,
    FineTuneJobResponse,
    FineTuneStatus,
    TrainingConfig,
    TrainingExample,
)

_job_repo = FineTuneJobRepository()

# In-memory cache for ACTIVE (running) jobs — allows real-time progress
# from the background thread without constant DB queries.
# Source of truth is the DB; this cache is evicted once the job completes.
_active_jobs: dict[str, FineTuneJob] = {}


def _persist_job_sync(job: FineTuneJob, loop: asyncio.AbstractEventLoop) -> None:
    """Save job state to DB from a background thread."""
    future = asyncio.run_coroutine_threadsafe(_job_repo.save(job), loop)
    try:
        future.result(timeout=10)
    except Exception as exc:
        logger.warning(f"Failed to persist job {job.job_id} state: {exc}")


# ── Dataset helpers ───────────────────────────────────────────────────────────

class DatasetPreparator:
    """Convert various input formats to HuggingFace Dataset."""

    @staticmethod
    def from_examples(examples: list[TrainingExample]) -> "datasets.Dataset":
        import datasets as hf_datasets

        records = []
        for ex in examples:
            if ex.system:
                prompt = f"<|system|>\n{ex.system}\n<|user|>\n"
            else:
                prompt = "<|user|>\n"
            if ex.input:
                prompt += f"{ex.instruction}\n\nInput: {ex.input}"
            else:
                prompt += ex.instruction
            prompt += f"\n<|assistant|>\n{ex.output}"
            records.append({"text": prompt})

        return hf_datasets.Dataset.from_list(records)

    @staticmethod
    def from_jsonl(path: str | Path) -> "datasets.Dataset":
        import datasets as hf_datasets
        return hf_datasets.load_dataset("json", data_files=str(path), split="train")

    @staticmethod
    def from_huggingface(dataset_name: str, split: str = "train") -> "datasets.Dataset":
        import datasets as hf_datasets
        return hf_datasets.load_dataset(dataset_name, split=split)


# ── Training callback ─────────────────────────────────────────────────────────

class ProgressCallback:
    def __init__(self, job: FineTuneJob, total_steps: int):
        self.job = job
        self.total_steps = total_steps

    def on_step_end(self, step: int, loss: float):
        self.job.current_loss = loss
        self.job.progress = min(0.99, step / self.total_steps) if self.total_steps else 0.0
        self.job.logs.append(f"Step {step}/{self.total_steps} — loss: {loss:.4f}")
        if len(self.job.logs) > 200:
            self.job.logs = self.job.logs[-200:]

    def on_epoch_end(self, epoch: int):
        self.job.current_epoch = epoch
        self.job.logs.append(f"Epoch {epoch} completed")


# ── Core trainer ──────────────────────────────────────────────────────────────

def _run_training(job: FineTuneJob, loop: asyncio.AbstractEventLoop) -> None:
    """Executed in a background thread."""
    cfg = job.config
    job.status = FineTuneStatus.PREPARING
    job.started_at = datetime.utcnow()
    job.logs.append(f"Starting fine-tune of '{cfg.base_model}'")
    _persist_job_sync(job, loop)

    try:
        import torch
        from transformers import (
            AutoModelForCausalLM,
            AutoTokenizer,
            BitsAndBytesConfig,
            TrainingArguments,
        )
        from peft import LoraConfig, get_peft_model, TaskType, prepare_model_for_kbit_training
        from trl import SFTTrainer, SFTConfig

        # ── 1. Load tokenizer ─────────────────────────────────────────────────
        job.logs.append("Loading tokenizer…")
        tokenizer = AutoTokenizer.from_pretrained(
            cfg.base_model,
            token=settings.HF_TOKEN,
            trust_remote_code=True,
        )
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.padding_side = "right"

        # ── 2. Quantization config ────────────────────────────────────────────
        bnb_config = None
        if cfg.load_in_4bit:
            job.logs.append("Configuring 4-bit NF4 quantization (QLoRA)…")
            bnb_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_use_double_quant=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=(
                    torch.float16 if cfg.bnb_4bit_compute_dtype == "float16" else torch.bfloat16
                ),
            )

        # ── 3. Load base model ────────────────────────────────────────────────
        job.logs.append(f"Loading base model '{cfg.base_model}'…")
        model = AutoModelForCausalLM.from_pretrained(
            cfg.base_model,
            quantization_config=bnb_config,
            device_map="auto",
            token=settings.HF_TOKEN,
            trust_remote_code=True,
        )

        if cfg.load_in_4bit:
            model = prepare_model_for_kbit_training(model)

        # ── 4. LoRA config ────────────────────────────────────────────────────
        if cfg.use_lora:
            lora = cfg.lora_config
            job.logs.append(
                f"Applying LoRA (r={lora.r}, alpha={lora.lora_alpha}, "
                f"modules={lora.target_modules})…"
            )
            peft_config = LoraConfig(
                r=lora.r,
                lora_alpha=lora.lora_alpha,
                lora_dropout=lora.lora_dropout,
                target_modules=lora.target_modules,
                bias=lora.bias,
                task_type=TaskType.CAUSAL_LM,
            )
        else:
            peft_config = None

        # ── 5. Dataset ────────────────────────────────────────────────────────
        job.status = FineTuneStatus.TRAINING
        job.logs.append("Preparing dataset…")

        if cfg.training_examples:
            dataset = DatasetPreparator.from_examples(cfg.training_examples)
        elif cfg.dataset_path:
            p = Path(cfg.dataset_path)
            if p.suffix == ".jsonl" or p.suffix == ".json":
                dataset = DatasetPreparator.from_jsonl(p)
            else:
                dataset = DatasetPreparator.from_huggingface(cfg.dataset_path)
        else:
            raise ValueError("Either training_examples or dataset_path must be provided")

        job.logs.append(f"Dataset ready — {len(dataset)} examples")

        # ── 6. Output dir ─────────────────────────────────────────────────────
        output_dir = Path(settings.MODELS_DIR) / cfg.output_model_name
        output_dir.mkdir(parents=True, exist_ok=True)

        # ── 7. Training args ──────────────────────────────────────────────────
        total_steps = (len(dataset) // (cfg.batch_size * cfg.gradient_accumulation_steps)) * cfg.num_epochs
        progress_cb = ProgressCallback(job, total_steps)

        training_args = SFTConfig(
            output_dir=str(output_dir),
            num_train_epochs=cfg.num_epochs,
            per_device_train_batch_size=cfg.batch_size,
            gradient_accumulation_steps=cfg.gradient_accumulation_steps,
            learning_rate=cfg.learning_rate,
            warmup_steps=cfg.warmup_steps,
            fp16=cfg.fp16,
            gradient_checkpointing=cfg.gradient_checkpointing,
            logging_steps=10,
            save_strategy="epoch",
            max_seq_length=cfg.max_seq_length,
            dataset_text_field="text",
            report_to="none",
        )

        # ── 8. SFTTrainer ─────────────────────────────────────────────────────
        from transformers import TrainerCallback

        class _ProgressHook(TrainerCallback):
            def on_log(self_, args, state, control, logs=None, **kwargs):
                if logs and "loss" in logs:
                    progress_cb.on_step_end(state.global_step, logs["loss"])
            def on_epoch_end(self_, args, state, control, **kwargs):
                progress_cb.on_epoch_end(int(state.epoch))

        trainer = SFTTrainer(
            model=model,
            args=training_args,
            train_dataset=dataset,
            tokenizer=tokenizer,
            peft_config=peft_config,
            callbacks=[_ProgressHook()],
        )

        job.logs.append("Training started…")
        trainer.train()

        # ── 9. Save ───────────────────────────────────────────────────────────
        job.logs.append("Saving model…")
        trainer.save_model(str(output_dir))
        tokenizer.save_pretrained(str(output_dir))

        # ── 10. Push to Hub (optional) ────────────────────────────────────────
        if cfg.push_to_hub and cfg.hf_repo_id:
            job.logs.append(f"Pushing to HuggingFace Hub: {cfg.hf_repo_id}…")
            trainer.model.push_to_hub(cfg.hf_repo_id, token=settings.HF_TOKEN)
            tokenizer.push_to_hub(cfg.hf_repo_id, token=settings.HF_TOKEN)

        job.status = FineTuneStatus.COMPLETED
        job.progress = 1.0
        job.output_path = str(output_dir)
        job.completed_at = datetime.utcnow()
        job.logs.append(f"Fine-tuning complete! Model saved to {output_dir}")
        _persist_job_sync(job, loop)
        _active_jobs.pop(job.job_id, None)  # evict from in-memory cache

    except Exception as exc:
        logger.exception(f"Fine-tune job {job.job_id} failed: {exc}")
        job.status = FineTuneStatus.FAILED
        job.error = str(exc)
        job.logs.append(f"ERROR: {exc}")
        _persist_job_sync(job, loop)
        _active_jobs.pop(job.job_id, None)


# ── Public service ────────────────────────────────────────────────────────────

class FineTuneService:
    async def create_job(self, config: TrainingConfig) -> FineTuneJob:
        job_id = str(uuid.uuid4())
        job = FineTuneJob(job_id=job_id, config=config)
        _active_jobs[job_id] = job
        await _job_repo.save(job)
        return job

    async def start_job(self, job_id: str) -> FineTuneJobResponse:
        job = _active_jobs.get(job_id) or await _job_repo.get(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        if job.status != FineTuneStatus.QUEUED:
            raise ValueError(f"Job {job_id} is already {job.status.value}")

        # Ensure the job is in the in-memory cache before the thread starts
        _active_jobs[job_id] = job

        loop = asyncio.get_event_loop()
        thread = threading.Thread(target=_run_training, args=(job, loop), daemon=True)
        thread.start()
        return FineTuneJobResponse(
            job_id=job_id,
            status=FineTuneStatus.TRAINING,
            message="Training started in background",
        )

    async def get_job(self, job_id: str) -> Optional[FineTuneJob]:
        # In-memory cache has live progress; fall back to DB for completed jobs
        return _active_jobs.get(job_id) or await _job_repo.get(job_id)

    async def list_jobs(self) -> list[FineTuneJob]:
        db_jobs = await _job_repo.list_all()
        # Overlay live in-memory state for active jobs
        merged: dict[str, FineTuneJob] = {j.job_id: j for j in db_jobs}
        for jid, job in _active_jobs.items():
            merged[jid] = job
        return list(merged.values())

    async def cancel_job(self, job_id: str) -> bool:
        job = _active_jobs.get(job_id) or await _job_repo.get(job_id)
        if job and job.status in (FineTuneStatus.QUEUED, FineTuneStatus.TRAINING):
            job.status = FineTuneStatus.FAILED
            job.error = "Cancelled by user"
            await _job_repo.save(job)
            _active_jobs.pop(job_id, None)
            return True
        return False

    def list_trained_models(self) -> list[dict]:
        models_dir = Path(settings.MODELS_DIR)
        result = []
        for d in models_dir.iterdir():
            if d.is_dir() and (d / "config.json").exists():
                result.append({
                    "name": d.name,
                    "path": str(d),
                    "size_mb": round(
                        sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1e6, 1
                    ),
                })
        return result

    # ── Document ingestion ────────────────────────────────────────────────────

    def ingest_document_for_training(
        self,
        file_path: str | Path,
        filename: str,
        chunk_size: int = 512,
        overlap: int = 64,
        fmt: str = "text",
    ) -> dict:
        """
        Process a document through the OCR/extraction pipeline, chunk the text,
        and save a JSONL dataset file in settings.DATASETS_DIR.

        Returns metadata dict with dataset_id, dataset_path, chunk_count, preview.
        """
        path = Path(file_path)
        processor = DocumentProcessor()
        doc = processor.process(path)

        if not doc.full_text.strip():
            raise ValueError("No text could be extracted from the document.")

        # Chunk the full text
        words = doc.full_text.split()
        chunks: list[str] = []
        step = max(1, chunk_size - overlap)
        i = 0
        while i < len(words):
            chunk_words = words[i: i + chunk_size]
            chunks.append(" ".join(chunk_words))
            i += step

        # Build JSONL records
        records: list[dict] = []
        for chunk in chunks:
            if not chunk.strip():
                continue
            if fmt == "instruction":
                records.append({
                    "instruction": "Summarise or answer questions about the following medical document excerpt.",
                    "input": chunk,
                    "output": "",  # user fills in or uses LLM to generate
                    "text": (
                        f"<|user|>\nSummarise or answer questions about the following medical document excerpt.\n\n"
                        f"Input: {chunk}\n<|assistant|>\n"
                    ),
                })
            else:
                records.append({"text": chunk})

        # Save to datasets dir
        dataset_id = str(uuid.uuid4())[:8]
        stem = Path(filename).stem[:40]
        dataset_filename = f"{stem}_{dataset_id}.jsonl"
        datasets_dir = Path(settings.DATASETS_DIR)
        datasets_dir.mkdir(parents=True, exist_ok=True)
        dataset_path = datasets_dir / dataset_filename

        with open(dataset_path, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

        logger.info(f"Saved training dataset: {dataset_path} ({len(records)} chunks)")

        return {
            "dataset_id": dataset_id,
            "dataset_path": str(dataset_path),
            "filename": filename,
            "chunk_count": len(records),
            "page_count": doc.metadata.page_count,
            "format": fmt,
            "preview": chunks[0][:300] if chunks else "",
        }

    def list_datasets(self) -> list[dict]:
        """List all JSONL files in the datasets directory."""
        datasets_dir = Path(settings.DATASETS_DIR)
        result = []
        if not datasets_dir.exists():
            return result
        for f in sorted(datasets_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                line_count = sum(1 for _ in open(f, encoding="utf-8"))
            except Exception:
                line_count = 0
            result.append({
                "dataset_id": f.stem.rsplit("_", 1)[-1] if "_" in f.stem else f.stem,
                "filename": f.name,
                "dataset_path": str(f),
                "chunk_count": line_count,
                "size_kb": round(f.stat().st_size / 1024, 1),
            })
        return result

    def delete_dataset(self, dataset_id: str) -> bool:
        """Delete a dataset file by its ID (last segment of stem)."""
        datasets_dir = Path(settings.DATASETS_DIR)
        for f in datasets_dir.glob("*.jsonl"):
            if f.stem.endswith(dataset_id):
                f.unlink()
                return True
        return False

    @staticmethod
    def prepare_ehr_dataset_template() -> list[TrainingExample]:
        """Return a minimal EHR domain template to help users get started."""
        return [
            TrainingExample(
                instruction="Summarise the following clinical note.",
                input="Patient is a 65-year-old male with a history of hypertension and type 2 diabetes. Presents with chest pain radiating to the left arm. ECG shows ST-elevation in leads II, III, aVF. Troponin elevated at 2.1 ng/mL.",
                output="65M with HTN/DM2 presenting with acute inferior STEMI (ST elevation II/III/aVF, troponin 2.1). Urgent cath lab activation indicated.",
                system="You are a clinical documentation assistant.",
            ),
            TrainingExample(
                instruction="Extract all medications from the following discharge summary.",
                input="The patient was discharged on metformin 1000mg BID, lisinopril 10mg QD, atorvastatin 40mg QHS, and aspirin 81mg QD.",
                output="Medications:\n1. Metformin 1000 mg twice daily\n2. Lisinopril 10 mg once daily\n3. Atorvastatin 40 mg at bedtime\n4. Aspirin 81 mg once daily",
                system="You are a clinical documentation assistant.",
            ),
            TrainingExample(
                instruction="What does this lab result indicate?",
                input="HbA1c: 9.2%",
                output="HbA1c of 9.2% indicates poor glycaemic control (target <7%). The patient's diabetes is inadequately managed and medication adjustment or lifestyle intervention should be considered.",
                system="You are a clinical documentation assistant.",
            ),
        ]
