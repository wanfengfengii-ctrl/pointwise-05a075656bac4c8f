from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from press.impressions import Impression


@dataclass(frozen=True)
class Surface:
    covered: tuple[int, ...]
    remaining: tuple[int, ...]
    counts: tuple[tuple[int, int], ...]

    def document(self):
        return {
            'covered': list(self.covered),
            'remaining': list(self.remaining),
            'counts': [{'region': region, 'count': count} for region, count in self.counts],
        }


def replay_surface(target: Iterable[int], impressions: Iterable[Impression]):
    counts = Counter()
    for imprint in impressions:
        counts.update(imprint.regions)
    return Surface(tuple(sorted(counts)), tuple(sorted(set(target).difference(counts))), tuple(sorted(counts.items())))
