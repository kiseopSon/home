from collections import Counter

def count_by_source(jobs: list) -> dict:
    """원천별 공고 개수를 집계한다."""
    return dict(Counter(job.source for job in jobs))
