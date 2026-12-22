# entities/term_entity.py
from typing import List, Optional

from sqlmodel import JSON, Column, Field, SQLModel

from entities.mixins.created_updated import TimeStampMixin
from entities.mixins.id_column import IdColumnMixin


class TermBase(SQLModel):
    """Канонический термин и варианты его распознавания.

    aliases — «косячные» слова из ASR («мозгадур», «мускуртур»), которые
    нужно приводить к canonical перед разметкой по словарям.
    """

    canonical: str = Field(index=True, nullable=False)
    aliases: List[str] = Field(sa_column=Column(JSON), default_factory=list)
    description: Optional[str] = Field(default=None)
    auto_match: bool = Field(default=True)
    is_active: bool = Field(default=True)


class TermEntity(TimeStampMixin, TermBase, IdColumnMixin, table=True):
    __tablename__ = "terms"


class TermCreate(TermBase):
    pass


class TermRead(TermBase):
    id: int


class TermUpdate(SQLModel):
    canonical: Optional[str] = None
    aliases: Optional[List[str]] = None
    description: Optional[str] = None
    auto_match: Optional[bool] = None
    is_active: Optional[bool] = None


class TermCorrection(SQLModel):
    alias: str
    canonical: str
    start_pos: int
    end_pos: int
    match_type: str


class TermPreviewRequest(SQLModel):
    text: str


class TermPreviewResponse(SQLModel):
    text: str
    corrected_text: str
    corrections: List[TermCorrection] = Field(default_factory=list)


class TermReanalyzeRequest(SQLModel):
    recording_ids: Optional[List[int]] = None
