"""Task types a saved plan can run. Register a new type here when one is added."""

from __future__ import annotations


class UnknownJob(Exception):
    """The plan names a type this process does not know how to run."""


class PollJob:
    kind = "poll"
    label = "轮询"


_TYPES: dict[str, PollJob] = {}


def register(job: PollJob) -> None:
    _TYPES[job.kind] = job


def get_job(kind: str) -> PollJob:
    job = _TYPES.get(kind)
    if job is None:
        raise UnknownJob(f"还没有这个任务类型：{kind}")
    return job


def job_types() -> list[dict[str, str]]:
    return [{"kind": job.kind, "label": job.label} for job in _TYPES.values()]


register(PollJob())
