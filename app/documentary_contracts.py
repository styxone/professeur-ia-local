"""Typed message envelope shared by documentary consumers."""
from typing import Literal
from pydantic import BaseModel, Field

Role = Literal["document", "translation", "pedagogy", "illustration", "composition", "evaluation", "quality", "voice"]
Priority = Literal["P0", "P1", "P2"]


class DocumentaryTask(BaseModel):
    task_id: str
    role: Role
    priority: Priority
    document_id: str
    revision: str
    dependencies: list[str] = Field(default_factory=list)
    attempt: int = Field(default=1, ge=1, le=2)


class DocumentaryResult(BaseModel):
    task: DocumentaryTask
    status: Literal["ready", "partial", "failed", "cancelled", "stale"]
    evidence_ids: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)

    def reusable_for(self, revision, dependencies):
        return (self.status in {"ready", "partial"} and self.task.revision == revision
                and set(self.task.dependencies) == set(dependencies))


class ResourceAdapter:
    """Translate logical requests to the phase 2A interface; the owner supplies the manager and types."""

    def __init__(self, manager, request_type, priority_type, workload_type):
        self.manager = manager
        self.request_type = request_type
        self.priority_type = priority_type
        self.workload_type = workload_type

    def acquire(self, task, workload, **options):
        priority = {"P0": "P0_INTERACTIVE", "P1": "P1_PREPARATION", "P2": "P2_BACKGROUND"}
        request = self.request_type(task_id=task.task_id, agent_role=task.role,
                                    priority=self.priority_type[priority[task.priority]],
                                    workload_type=self.workload_type[workload], **options)
        return self.manager.acquire(request)

    def cancel(self, task_id):
        return self.manager.cancel(task_id)
