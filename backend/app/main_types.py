from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator


class QuestionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    role: str = Field(default="Software Engineer", min_length=2, max_length=100)
    topic: str = Field(default="Data Structures", min_length=2, max_length=100)
    practice_focus: str = Field(default="", max_length=240)
    resume_text: str = Field(default="", max_length=4000)
    job_description: str = Field(default="", max_length=3000)
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] = "Beginner"

    @field_validator('resume_text', 'job_description', 'practice_focus')
    @classmethod
    def no_null_bytes(cls, value):
        if '\x00' in value:
            raise ValueError('Remove null characters from interview context.')
        return value


class QuestionResponse(BaseModel):
    question: str
    model: str
