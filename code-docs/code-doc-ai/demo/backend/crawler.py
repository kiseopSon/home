from dataclasses import dataclass

@dataclass
class Job:
    title: str
    source: str

def filter_jobs(jobs: list[Job], keywords: list[str]) -> list[Job]:
    """제목에 개발직군 키워드가 포함된 공고를 반환한다."""
    return [job for job in jobs if any(k.lower() in job.title.lower() for k in keywords)]

def collect_jobs(rows: list[dict], source: str) -> list[Job]:
    """원천 데이터에서 제목과 출처를 정규화한다."""
    return [Job(row['title'], source) for row in rows if row.get('title')]
