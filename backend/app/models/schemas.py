from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from enum import Enum


# ── Enums ────────────────────────────────────────────────────────────────────

class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ModelProvider(str, Enum):
    CLAUDE = "claude"
    OLLAMA = "ollama"
    HUGGINGFACE = "huggingface"


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FineTuneStatus(str, Enum):
    QUEUED = "queued"
    PREPARING = "preparing"
    TRAINING = "training"
    COMPLETED = "completed"
    FAILED = "failed"


class OCREngine(str, Enum):
    EASYOCR = "easyocr"
    TESSERACT = "tesseract"
    AUTO = "auto"


# ── Document Schemas ──────────────────────────────────────────────────────────

class BoundingBox(BaseModel):
    x: float
    y: float
    width: float
    height: float
    page: int = 0


class TextBlock(BaseModel):
    text: str
    confidence: float
    bbox: BoundingBox
    block_type: str = "text"  # text, title, table, figure, etc.
    font_size: Optional[float] = None
    is_bold: Optional[bool] = None


class TableCell(BaseModel):
    text: str
    row: int
    col: int
    row_span: int = 1
    col_span: int = 1


class Table(BaseModel):
    cells: List[TableCell]
    rows: int
    cols: int
    bbox: BoundingBox
    page: int = 0


class DocumentPage(BaseModel):
    page_number: int
    width: float
    height: float
    text_blocks: List[TextBlock] = []
    tables: List[Table] = []
    raw_text: str = ""
    confidence: float = 1.0


class DocumentMetadata(BaseModel):
    filename: str
    file_size: int
    file_type: str
    page_count: int = 1
    created_at: datetime = Field(default_factory=datetime.utcnow)
    ocr_engine: Optional[str] = None
    processing_time_ms: Optional[int] = None


class ProcessedDocument(BaseModel):
    document_id: str
    metadata: DocumentMetadata
    pages: List[DocumentPage]
    full_text: str
    status: DocumentStatus = DocumentStatus.COMPLETED
    error: Optional[str] = None


class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus
    message: str


# ── Chat Schemas ──────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    document_ids: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    document_ids: Optional[List[str]] = None
    model_provider: ModelProvider = ModelProvider.CLAUDE
    model_name: Optional[str] = None
    system_prompt: Optional[str] = None
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=1, le=8192)
    stream: bool = False


class ChatResponse(BaseModel):
    conversation_id: str
    message: ChatMessage
    model_used: str
    usage: Optional[Dict[str, int]] = None
    document_context: Optional[List[str]] = None


class ConversationHistory(BaseModel):
    conversation_id: str
    messages: List[ChatMessage]
    created_at: datetime
    updated_at: datetime
    document_ids: List[str] = []


# ── Fine-tuning Schemas ───────────────────────────────────────────────────────

class TrainingExample(BaseModel):
    instruction: str
    input: Optional[str] = None
    output: str
    system: Optional[str] = None


class LoRAConfig(BaseModel):
    r: int = Field(default=16, ge=1, le=256)
    lora_alpha: int = Field(default=32)
    lora_dropout: float = Field(default=0.1, ge=0.0, le=1.0)
    target_modules: List[str] = ["q_proj", "v_proj", "k_proj", "o_proj"]
    bias: str = "none"


class TrainingConfig(BaseModel):
    base_model: str = "meta-llama/Llama-3.2-3B-Instruct"
    output_model_name: str
    dataset_path: Optional[str] = None
    training_examples: Optional[List[TrainingExample]] = None

    # Training hyperparams
    num_epochs: int = Field(default=3, ge=1, le=100)
    batch_size: int = Field(default=4, ge=1, le=64)
    learning_rate: float = Field(default=2e-4, gt=0)
    warmup_steps: int = Field(default=100, ge=0)
    max_seq_length: int = Field(default=2048, ge=128)
    gradient_accumulation_steps: int = Field(default=4, ge=1)

    # LoRA config
    use_lora: bool = True
    lora_config: LoRAConfig = Field(default_factory=LoRAConfig)

    # Quantization
    load_in_4bit: bool = True
    bnb_4bit_compute_dtype: str = "float16"

    # Hardware
    fp16: bool = True
    gradient_checkpointing: bool = True

    # Hugging Face
    push_to_hub: bool = False
    hf_repo_id: Optional[str] = None


class FineTuneJob(BaseModel):
    job_id: str
    config: TrainingConfig
    status: FineTuneStatus = FineTuneStatus.QUEUED
    progress: float = 0.0
    current_epoch: int = 0
    current_loss: Optional[float] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    output_path: Optional[str] = None
    logs: List[str] = []


class FineTuneJobResponse(BaseModel):
    job_id: str
    status: FineTuneStatus
    message: str


# ── Model Schemas ─────────────────────────────────────────────────────────────

class ModelInfo(BaseModel):
    name: str
    provider: ModelProvider
    display_name: str
    context_length: int
    supports_vision: bool = False
    is_local: bool = False
    size_gb: Optional[float] = None
    description: Optional[str] = None


class AvailableModels(BaseModel):
    models: List[ModelInfo]


# ── OCR Schemas ───────────────────────────────────────────────────────────────

class OCRRequest(BaseModel):
    document_id: str
    engine: OCREngine = OCREngine.AUTO
    enhance_image: bool = True
    languages: List[str] = ["en"]
    extract_tables: bool = True
    extract_layout: bool = True


class OCRResult(BaseModel):
    document_id: str
    text: str
    confidence: float
    blocks: List[TextBlock]
    tables: List[Table]
    processing_time_ms: int
    engine_used: str


# ── Model Comparison Schemas ──────────────────────────────────────────────────

class ModelCompareRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4096)
    base_model: str = "llama3.2"          # Ollama model name for the base Llama
    fine_tuned_model: str                  # Local model dir name under MODELS_DIR
    max_tokens: int = Field(default=512, ge=1, le=4096)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    system_prompt: Optional[str] = None


class ModelCompareResult(BaseModel):
    model_name: str
    response: str
    latency_ms: int
    tokens_generated: Optional[int] = None
    error: Optional[str] = None


class ModelCompareResponse(BaseModel):
    prompt: str
    base: ModelCompareResult
    fine_tuned: ModelCompareResult
