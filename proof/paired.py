from collections import Counter, defaultdict

from workshop_http import Problem, identifier, positive_id

POLICY = 'allocated'
MAX_STOCK = 2**63 - 1


def exact_cover_walks(target, plates):
    """Every distinct set of named plates that inks each target region once."""
    candidates = tuple(
        (plate.plate_id, frozenset(plate.regions))
        for plate in sorted(plates, key=lambda value: value.plate_id)
        if plate.regions
    )
    by_region = defaultdict(list)
    for plate_id, regions in candidates:
        for region in regions:
            by_region[region].append((plate_id, regions))

    found = set()

    def search(remaining, chosen):
        if not remaining:
            found.add(frozenset(chosen))
            return
        region = min(remaining)
        for plate_id, regions in by_region.get(region, ()):
            if plate_id not in chosen and regions <= remaining:
                search(remaining - regions, chosen | {plate_id})

    search(frozenset(target), frozenset())
    return frozenset(found)


def _material_key(material):
    return (len(material), tuple(sorted(material)))


def allocate_two_stations(layout, stock):
    """Split the lot's films between two stations under the `allocated` policy.

    A station receives one film per plate allocated to it and may compose any
    legal complete selection from those films.  Each material holds the plates
    of two different complete selections, so its station keeps at least two
    ways to finish.  The two materials together must fit the lot stock, so
    either station's legal way never draws a film the other was given.
    """
    eligible = [plate for plate in layout.definition.plates if stock.get(plate.plate_id, 0) >= 1]
    walks = exact_cover_walks(layout.definition.target, eligible)
    materials = sorted(
        {left | right for left in walks for right in walks if left != right},
        key=_material_key,
    )
    for left in materials:
        for right in materials:
            usage = Counter(left)
            usage.update(right)
            if all(used <= stock.get(plate_id, 0) for plate_id, used in usage.items()):
                return left, right
    return None


def parse_pair_request(data):
    lot_id = identifier(data.get('lot_id'), 'lot_id')
    issue_id = positive_id(data.get('issue_id'), 'issue_id')
    sheets = data.get('sheets')
    if not isinstance(sheets, list) or len(sheets) != 2:
        raise Problem(400, 'invalid_sheets')
    pairs = []
    for index, entry in enumerate(sheets):
        if not isinstance(entry, dict):
            raise Problem(400, 'invalid_sheets', index=index)
        pairs.append((
            identifier(entry.get('station_id'), f'sheets[{index}].station_id'),
            identifier(entry.get('sheet_id'), f'sheets[{index}].sheet_id'),
        ))
    if pairs[0][0] == pairs[1][0]:
        raise Problem(400, 'duplicate_station', station_id=pairs[0][0])
    if pairs[0][1] == pairs[1][1]:
        raise Problem(400, 'duplicate_sheet', sheet_id=pairs[0][1])
    stock = data.get('stock')
    if not isinstance(stock, dict):
        raise Problem(400, 'invalid_stock')
    ordered = sorted(pairs, key=lambda pair: pair[0])
    return lot_id, issue_id, [{'station_id': station, 'sheet_id': sheet}
                              for station, sheet in ordered], stock


def normalize_stock(layout, raw_stock):
    known = {plate.plate_id for plate in layout.definition.plates}
    for key in raw_stock:
        if not isinstance(key, str) or key not in known:
            raise Problem(400, 'unknown_plate', plate_id=key)
    values = {}
    for plate in layout.definition.plates:
        value = raw_stock.get(plate.plate_id, 0)
        if type(value) is not int or not 0 <= value <= MAX_STOCK:
            raise Problem(400, 'invalid_stock_value', plate_id=plate.plate_id)
        values[plate.plate_id] = value
    return values


def canonical_request(issue_id, sheets, stock):
    """Sheet order and stock key order do not make a different application.

    Omitted plates count as zero films, so an explicit zero is the same as
    omission and is left out of the canonical form.
    """
    return {'issue_id': issue_id, 'sheets': list(sheets),
            'stock': {plate_id: stock[plate_id] for plate_id in sorted(stock)
                      if stock[plate_id]}}


def build_tickets(pair_id, lot_id, issue_id, sheets, left, right):
    """One fixed ticket per station; sheets arrive in canonical station order."""
    tickets = []
    for binding, material in zip(sheets, (left, right)):
        tickets.append({
            'pair_id': pair_id,
            'lot_id': lot_id,
            'issue_id': issue_id,
            'station_id': binding['station_id'],
            'sheet_id': binding['sheet_id'],
            'policy': POLICY,
            'plate_ids': sorted(material),
        })
    return tickets


def ticket_for(tickets, station_id):
    for ticket in tickets:
        if ticket['station_id'] == station_id:
            return ticket
    return None
