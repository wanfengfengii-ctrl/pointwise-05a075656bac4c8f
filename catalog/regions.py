from dataclasses import dataclass

from workshop_http import Problem


@dataclass(frozen=True)
class RegionDomain:
    first: int = 1
    last: int = 16

    def contains(self, value):
        return type(value) is int and self.first <= value <= self.last


def normalize_regions(values, domain: RegionDomain, *, field: str):
    if not isinstance(values, list) or not values:
        raise Problem(400, 'invalid_region_set', field=field)
    for value in values:
        if not domain.contains(value):
            raise Problem(400, 'invalid_region', field=field)
    return tuple(sorted(set(values)))
