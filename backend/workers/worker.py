"""Worker entrypoint — starts the RQ worker."""
from __future__ import annotations

import redis
from rq import Queue, Worker

from app.config import settings


def main():
    conn = redis.from_url(settings.REDIS_URL)
    queue = Queue("default", connection=conn)
    worker = Worker([queue], connection=conn)
    print("Starting Faceless Studio worker...")
    worker.work()


if __name__ == "__main__":
    main()