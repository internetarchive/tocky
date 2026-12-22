from typing import Literal

JobType = Literal['toc', 'description']
JOB_TYPES: tuple[JobType, ...] = ('toc', 'description')


def get_job_type(record: dict) -> JobType:
  """Jobs created before job types existed have no `job_type`; they're all TOC jobs."""
  return record.get('job_type') or 'toc'
