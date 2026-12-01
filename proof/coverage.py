from collections import defaultdict
from functools import lru_cache
from typing import Iterable

from catalog.plates import Plate


class _CoverSearch:
    def __init__(self, plates: Iterable[Plate]):
        self.candidates = tuple(
            (plate.plate_id, frozenset(plate.regions))
            for plate in sorted(plates, key=lambda value: value.plate_id)
        )
        by_region = defaultdict(list)
        for candidate in self.candidates:
            for region in candidate[1]:
                by_region[region].append(candidate)

        @lru_cache(maxsize=None)
        def solve(remaining):
            if not remaining:
                return ()
            for plate_id, regions in by_region.get(min(remaining), ()):
                if regions <= remaining:
                    tail = solve(remaining - regions)
                    if tail is not None:
                        return (plate_id, *tail)
            return None

        self.solve = solve


def find_exact_cover(regions: Iterable[int], plates: Iterable[Plate]):
    return _CoverSearch(plates).solve(frozenset(regions))


def legal_next_plates(regions: Iterable[int], plates: Iterable[Plate]):
    remaining = frozenset(regions)
    search = _CoverSearch(plates)
    return tuple(
        plate_id for plate_id, coverage in search.candidates
        if coverage and coverage <= remaining and search.solve(remaining - coverage) is not None
    )
