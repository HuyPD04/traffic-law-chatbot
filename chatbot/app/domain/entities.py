
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from enum import Enum

class VehicleType(str, Enum):
    
    MOTORCYCLE = "motorcycle"
    CAR = "car"
    TRUCK = "truck"
    BUS = "bus"
    BICYCLE = "bicycle"
    OTHER = "other"

    @classmethod
    def from_vietnamese(cls, text: str) -> "VehicleType":
        t = text.lower()
        if any(k in t for k in ("xe máy", "mô tô", "moto", "xe gắn máy", "xe số", "xe tay ga")):
            return cls.MOTORCYCLE
        if any(k in t for k in ("ô tô", "xe hơi", "xe con", "xe 4 bánh", "xe 4 chỗ", "xe 7 chỗ")):
            return cls.CAR
        if any(k in t for k in ("xe tải", "xe container", "xe đầu kéo", "xe ben")):
            return cls.TRUCK
        if any(k in t for k in ("xe khách", "xe buýt", "xe bus", "xe giường nằm")):
            return cls.BUS
        if any(k in t for k in ("xe đạp", "xe đạp điện")):
            return cls.BICYCLE
        return cls.OTHER

class ViolationType(str, Enum):
    SPEEDING = "speeding"
    RED_LIGHT = "red_light"
    WRONG_LANE = "wrong_lane"
    NO_HELMET = "no_helmet"
    DRUNK_DRIVING = "drunk_driving"
    NO_LICENSE = "no_license"
    PHONE_USAGE = "phone_usage"
    PARKING = "parking"
    OVERLOAD = "overload"
    SIGNAL = "signal"
    OTHER = "other"

    @classmethod
    def from_vietnamese(cls, text: str) -> "ViolationType":
        t = text.lower()

        if any(k in t for k in ("nồng độ cồn", "rượu", "bia", "say xỉn", "ma tuý", "ma túy")):
            return cls.DRUNK_DRIVING

        if any(k in t for k in ("đèn đỏ", "đèn vàng", "vượt đèn", "tín hiệu đèn")):
            return cls.RED_LIGHT

        if any(k in t for k in ("tốc độ", "quá tốc", "chạy nhanh", "phóng nhanh")):
            return cls.SPEEDING

        if any(k in t for k in ("mũ bảo hiểm", "không đội mũ", "thiếu mũ")):
            return cls.NO_HELMET

        if any(k in t for k in ("bằng lái", "giấy phép lái xe", "gplx", "giấy đăng ký",
                                  "không có giấy", "giấy tờ xe")):
            return cls.NO_LICENSE

        if any(k in t for k in ("điện thoại", "nghe gọi", "nhắn tin", "dùng điện thoại")):
            return cls.PHONE_USAGE

        if any(k in t for k in ("làn đường", "sai làn", "lấn tuyến", "lấn đường",
                                  "tạt đầu", "lạng lách", "đánh võng", "vượt ẩu")):
            return cls.WRONG_LANE

        if any(k in t for k in ("chở quá", "kẹp 3", "kẹp ba", "kẹp 4", "quá tải",
                                  "chở người", "chở hàng quá")):
            return cls.OVERLOAD

        if any(k in t for k in ("đỗ xe", "đậu xe", "dừng xe", "đỗ sai")):
            return cls.PARKING

        if any(k in t for k in ("hiệu lệnh", "biển báo", "không chấp hành", "bỏ chạy",
                                  "chống người thi hành")):
            return cls.SIGNAL

        return cls.OTHER

class DocumentSource(str, Enum):
    DATABASE = "database"
    VECTOR_STORE = "vector_store"
    GRAPH_STORE = "graph_store"
    WEB_SEARCH = "web_search"

@dataclass
class LegalDocument:

    content: str
    source: DocumentSource

    article_id: Optional[str] = None
    law_name: Optional[str] = None

    node_id: Optional[str] = None

    vehicle: Optional[VehicleType] = None
    score: Optional[float] = None

    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.content or not self.content.strip():
            raise ValueError("LegalDocument.content cannot be empty.")
        if self.score is not None and not (0.0 <= self.score <= 1.0):
            raise ValueError(f"score must be in [0.0, 1.0], got {self.score}.")

    def __repr__(self) -> str:
        score_str = f", score={self.score:.2f}" if self.score is not None else ""
        return (
            f"LegalDocument(source={self.source.value!r}, "
            f"node_id={self.node_id!r}{score_str}, "
            f"content={self.content[:60]!r}...)"
        )

    def get_citation(self) -> str:
        parts = []
        if self.article_id:
            parts.append(self.article_id)
        if self.law_name:
            parts.append(self.law_name)

        if not parts:
            return "Theo văn bản pháp luật"

        return "Theo " + " - ".join(parts)

    def to_context_string(self) -> str:
        source_label = "internet" if self.source == DocumentSource.WEB_SEARCH else "cơ sở dữ liệu"
        citation = self.get_citation()
        return f"[Nguồn: {citation} | {source_label}]\n{self.content.strip()}"

    def is_from_database(self) -> bool:
        return self.source in (
            DocumentSource.DATABASE,
            DocumentSource.VECTOR_STORE,
            DocumentSource.GRAPH_STORE,
        )

    def is_relevant(self, threshold: float = 0.65) -> bool:
        if self.source != DocumentSource.VECTOR_STORE:
            return True
        if self.score is None:
            return True
        return self.score >= threshold

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "source": self.source.value,
            "article_id": self.article_id,
            "law_name": self.law_name,
            "node_id": self.node_id,
            "vehicle": self.vehicle.value if self.vehicle else None,
            "score": self.score,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LegalDocument":
        known_fields = {
            "content", "source", "article_id", "law_name",
            "node_id", "vehicle", "score", "metadata",
        }
        clean = {k: v for k, v in data.items() if k in known_fields}

        if "source" in clean:
            clean["source"] = DocumentSource(clean["source"])
        if clean.get("vehicle"):
            clean["vehicle"] = VehicleType(clean["vehicle"])

        return cls(**clean)

@dataclass
class Violation:

    violation_name: str
    violation_type: ViolationType
    penalty_min: int
    penalty_max: int
    law_article: str
    law_name: str

    node_id: Optional[str] = None
    vehicle_type: Optional[VehicleType] = None
    additional_penalties: Optional[str] = None
    description: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.violation_name.strip():
            raise ValueError("Violation.violation_name cannot be empty.")
        if self.penalty_min < 0:
            raise ValueError("Violation.penalty_min cannot be negative.")
        if self.penalty_max < self.penalty_min:
            raise ValueError("penalty_max must be >= penalty_min.")
        if not self.law_article.strip():
            raise ValueError("Violation.law_article cannot be empty.")
        if not self.law_name.strip():
            raise ValueError("Violation.law_name cannot be empty.")

    def __repr__(self) -> str:
        return (
            f"Violation({self.violation_name!r}, "
            f"vehicle={self.vehicle_type.value if self.vehicle_type else 'all'!r}, "
            f"penalty={self.get_penalty_range()}, "
            f"ref={self.law_article!r})"
        )

    def get_penalty_range(self) -> str:
        lo = _fmt_vnd(self.penalty_min)
        hi = _fmt_vnd(self.penalty_max)
        if self.penalty_min == self.penalty_max:
            return f"{lo} VNĐ"
        return f"{lo} - {hi} VNĐ"

    def is_severe(self, threshold: int = 5_000_000) -> bool:
        return self.penalty_min >= threshold

    def to_legal_document(self) -> LegalDocument:
        content = self._build_content()
        return LegalDocument(
            content=content,
            source=DocumentSource.GRAPH_STORE,
            article_id=self.law_article,
            law_name=self.law_name,
            node_id=self.node_id,
            vehicle=self.vehicle_type,
            score=None,
        )

    def _build_content(self) -> str:
        lines = [f"Lỗi vi phạm: {self.violation_name}"]

        if self.vehicle_type:
            lines.append(f"Loại phương tiện: {self.vehicle_type.value}")

        lines.append(f"Mức phạt tiền: {self.get_penalty_range()}")

        if self.additional_penalties:
            lines.append(f"Hình thức phạt bổ sung: {self.additional_penalties}")

        lines.append(f"Căn cứ pháp lý: {self.law_article} - {self.law_name}")

        if self.description:
            lines.append(f"Nội dung hành vi: {self.description}")

        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "violation_name": self.violation_name,
            "violation_type": self.violation_type.value,
            "penalty_min": self.penalty_min,
            "penalty_max": self.penalty_max,
            "law_article": self.law_article,
            "law_name": self.law_name,
            "node_id": self.node_id,
            "vehicle_type": self.vehicle_type.value if self.vehicle_type else None,
            "additional_penalties": self.additional_penalties,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Violation":
        known_fields = {
            "violation_name", "violation_type", "penalty_min", "penalty_max",
            "law_article", "law_name", "node_id", "vehicle_type",
            "additional_penalties", "description",
        }
        clean = {k: v for k, v in data.items() if k in known_fields}

        if "violation_type" in clean:
            clean["violation_type"] = ViolationType(clean["violation_type"])
        if clean.get("vehicle_type"):
            clean["vehicle_type"] = VehicleType(clean["vehicle_type"])

        return cls(**clean)

def create_violation(
    violation_name: str,
    penalty_min: int,
    penalty_max: int,
    law_article: str,
    law_name: str,
    **kwargs: Any,
) -> Violation:
    if "violation_type" not in kwargs:
        kwargs["violation_type"] = ViolationType.from_vietnamese(violation_name)

    return Violation(
        violation_name=violation_name,
        penalty_min=penalty_min,
        penalty_max=penalty_max,
        law_article=law_article,
        law_name=law_name,
        **kwargs,
    )

def _fmt_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".")

def merge_documents(
    graph_docs: List[LegalDocument],
    vector_docs: List[LegalDocument],
) -> List[LegalDocument]:
    seen_ids: set = set()
    result: List[LegalDocument] = []

    for doc in graph_docs + vector_docs:
        if doc.node_id:
            if doc.node_id in seen_ids:
                continue
            seen_ids.add(doc.node_id)
        result.append(doc)

    return result
