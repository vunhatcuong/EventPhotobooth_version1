from dataclasses import dataclass, field
from datetime import datetime


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


@dataclass
class Session:
    session_id: str
    created_at: str = field(default_factory=now)
    status: str = 'selecting'
    template: str = ''
    originals: list = field(default_factory=list)
    final_image: str = ''
    print_jobs: list = field(default_factory=list)
    attempt: int = 1

    def name(self, number=None):
        suffix = f'_{number:02d}' if number else ''
        attempt = f'_a{self.attempt}' if self.attempt > 1 else ''
        return self.session_id + suffix + attempt + '.jpg'
