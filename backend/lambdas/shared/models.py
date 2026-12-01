"""
Shared Pydantic data models used across all Lambda functions.
"""
from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field
from enum import Enum
import uuid
from datetime import datetime, timezone


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class AnomalySeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class AnomalyType(str, Enum):
    MATH_ERROR = "MATH_ERROR"
    DATE_INCONSISTENCY = "DATE_INCONSISTENCY"
    UNUSUAL_PRICE = "UNUSUAL_PRICE"
    NON_STANDARD_FORMAT = "NON_STANDARD_FORMAT"
    TAX_IRREGULARITY = "TAX_IRREGULARITY"
    DUPLICATE_ITEM = "DUPLICATE_ITEM"
    MISSING_FIELD = "MISSING_FIELD"
    OTHER = "OTHER"


class ProcessingStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    DELETION_PENDING = "DELETION_PENDING"
    DELETING = "DELETING"
    DELETED = "DELETED"


class LineItem(BaseModel):
    item: str
    price: str
    quantity: Optional[str] = None
    bag_count: Optional[str] = None
    net_weight: Optional[str] = None
    unit_of_measure: Optional[str] = None
    unit_price: Optional[str] = None
    rate_basis: Optional[str] = None
    translated_item: Optional[str] = None


class Anomaly(BaseModel):
    type: AnomalyType
    severity: AnomalySeverity
    description: str
    field: Optional[str] = None


class Invoice(BaseModel):
    tenant_id: str
    invoice_id: str
    invoice_number: Optional[str] = None
    vendor_name: Optional[str] = None
    due_date: Optional[str] = None
    receipt_date: Optional[str] = None
    total_amount: Optional[str] = None
    subtotal: Optional[str] = None
    tax: Optional[str] = None
    currency: Optional[str] = "UNKNOWN"
    status: ProcessingStatus = ProcessingStatus.PENDING
    risk_score: Optional[int] = None
    risk_level: Optional[RiskLevel] = None
    risk_assessment: Optional[dict] = None
    currency_details: Optional[dict] = None
    document_context: Optional[dict] = None
    advanced_details: Optional[dict] = None
    financial_reconciliation: Optional[dict] = None
    financial_summary: Optional[str] = None
    ai_analysis_status: Optional[str] = None
    confirmed_findings: List[dict] = Field(default_factory=list)
    ai_observations: List[dict] = Field(default_factory=list)
    risk_explanation: Optional[dict] = None
    quality_assessment: Optional[dict] = None
    line_items: List[LineItem] = Field(default_factory=list)
    anomalies: List[Anomaly] = Field(default_factory=list)
    ai_explanation: Optional[str] = None
    s3_key: Optional[str] = None
    processed_text_s3_key: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    processed_at: Optional[str] = None
    processing_time_ms: Optional[int] = None
    raw_textract_response: Optional[dict] = None


class ProcessingJob(BaseModel):
    job_id: str
    invoice_id: str
    tenant_id: str
    status: ProcessingStatus = ProcessingStatus.PENDING
    stage: Optional[str] = None
    error_message: Optional[str] = None
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))


class AIAnalysisResult(BaseModel):
    anomalies: List[Anomaly] = Field(default_factory=list)
    summary: str = ""
    confidence: float = 0.0
    analysis_status: str = "AVAILABLE"


class PipelinePayload(BaseModel):
    """
    Passed between Step Functions states.
    Each Lambda reads this, adds its output, and returns it.
    """
    invoice_id: str
    tenant_id: str
    s3_key: str
    job_id: str
    # Populated by OCR Lambda
    ocr_data: Optional[dict] = None
    # Populated by AI Analysis Lambda
    ai_result: Optional[dict] = None
    # Populated by Risk Scoring Lambda
    risk_score: Optional[int] = None
    risk_level: Optional[str] = None
    risk_assessment: Optional[dict] = None
    financial_reconciliation: Optional[dict] = None
    financial_summary: Optional[str] = None
