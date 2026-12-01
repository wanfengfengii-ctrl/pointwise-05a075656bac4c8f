from tests.support import WorkshopTests, impression_order


TWO_REGION = [
    ('A', [1]), ('B', [2]), ('C', [1, 2]), ('D', [1, 2]), ('E', [1, 2]),
]
FOUR_REGION = [
    ('A', [1]), ('B', [2]), ('C', [3]), ('D', [4]), ('E', [1, 2]), ('F', [3, 4]),
    ('G', [1, 3]), ('H', [2, 4]), ('J', [1, 4]), ('K', [2, 3]),
]
STOCK = {plate: 1 for plate, _ in TWO_REGION}


class PairedTests(WorkshopTests):
    def publish(self, artwork, plates, target):
        revision = self.request('proof', '/revisions', 201, {
            'artwork_id': artwork, 'target': target,
            'plates': [{'plate_id': plate, 'regions': regions} for plate, regions in plates],
        })
        return self.request('proof', '/layouts', 201, {'revision_id': revision['revision_id']})

    def application(self, lot_id, issue_id, stock, sheets=(('left', 'P1'), ('right', 'P2'))):
        return {
            'lot_id': lot_id, 'issue_id': issue_id,
            'sheets': [{'station_id': station, 'sheet_id': sheet} for station, sheet in sheets],
            'stock': stock,
        }

    def sign(self, lot_id, issue_id, stock):
        return self.request('proof', '/paired-runs', 201,
                            self.application(lot_id, issue_id, stock))

    def ticket(self, lot_id, station):
        return self.request('proof', f'/paired-runs/{lot_id}/tickets/{station}', 200)

    def mount_paired(self, station, sheet, issue_id, lot_id):
        return self.request('press', '/mounts', 201, {
            'station_id': station, 'sheet_id': sheet, 'issue_id': issue_id, 'lot_id': lot_id,
        })

    def test_allocated_tickets_keep_two_ways_and_fit_stock(self):
        layout = self.publish('two', TWO_REGION, [1, 2])
        signed = self.sign('show', layout['issue_id'], STOCK)
        self.assertEqual('allocated', signed['policy'])
        self.assertEqual(2, len(signed['tickets']))
        seen = {}
        for name in ('left', 'right'):
            ticket = self.ticket('show', name)
            self.assertEqual(signed['pair_id'], ticket['pair_id'])
            self.assertEqual((layout['issue_id'], 'show'), (ticket['issue_id'], ticket['lot_id']))
            self.assertEqual('allocated', ticket['policy'])
            seen[name] = set(ticket['plate_ids'])
        for plate, _ in TWO_REGION:
            self.assertLessEqual(sum(plate in seen[name] for name in seen), 1)

    def test_short_stock_has_no_tickets(self):
        layout = self.publish('two', TWO_REGION, [1, 2])
        rejected = self.request('proof', '/paired-runs', 409,
                                self.application('short', layout['issue_id'],
                                                 {'A': 1, 'B': 1, 'C': 1, 'D': 1, 'E': 0}),
                                'no_paired_solution')
        self.assertNotIn('tickets', rejected)
        self.assertEqual({}, {value: True for value in rejected if value == 'tickets'})
        for station in ('left', 'right'):
            self.request('proof', f'/paired-runs/short/tickets/{station}', 404,
                         error='paired_run_not_found')

    def test_repeat_request_is_stable_and_changes_are_rejected(self):
        layout = self.publish('two', TWO_REGION, [1, 2])
        first = self.sign('show', layout['issue_id'], STOCK)
        reversed_sheets = [('right', 'P2'), ('left', 'P1')]
        again = self.request('proof', '/paired-runs', 200,
                             self.application('show', layout['issue_id'], STOCK, reversed_sheets))
        self.assertEqual(first, again)
        self.request('proof', '/paired-runs', 409,
                     self.application('show', layout['issue_id'], {**STOCK, 'A': 2}),
                     'paired_run_conflict')
        self.assertEqual(first, self.request('proof', '/paired-runs', 200,
                                             self.application('show', layout['issue_id'], STOCK)))

    def test_mount_checks_station_sheet_and_issue(self):
        layout = self.publish('two', TWO_REGION, [1, 2])
        self.sign('show', layout['issue_id'], STOCK)
        self.request('press', '/mounts', 409, {
            'station_id': 'left', 'sheet_id': 'P2', 'issue_id': layout['issue_id'],
            'lot_id': 'show',
        }, 'paired_ticket_mismatch')
        self.request('press', '/mounts', 409, {
            'station_id': 'left', 'sheet_id': 'other', 'issue_id': layout['issue_id'],
            'lot_id': 'show',
        }, 'paired_ticket_mismatch')
        other = self.publish('other', TWO_REGION, [1, 2])
        self.request('press', '/mounts', 409, {
            'station_id': 'left', 'sheet_id': 'P1', 'issue_id': other['issue_id'],
            'lot_id': 'show',
        }, 'paired_ticket_mismatch')
        self.request('press', '/mounts', 404, {
            'station_id': 'left', 'sheet_id': 'P1', 'issue_id': layout['issue_id'],
            'lot_id': 'missing',
        }, 'paired_run_not_found')
        self.assertEqual('mounted', self.mount_paired('left', 'P1', layout['issue_id'], 'show')['status'])

    def test_impressions_stay_inside_ticket(self):
        layout = self.publish('two', TWO_REGION, [1, 2])
        signed = self.sign('show', layout['issue_id'], STOCK)
        self.mount_paired('left', 'P1', layout['issue_id'], 'show')
        left = set(self.ticket('show', 'left')['plate_ids'])
        right = set(self.ticket('show', 'right')['plate_ids'])
        blank = self.read_sheet('P1')
        self.assertEqual(signed['pair_id'], blank['pair_id'])
        self.assertEqual(sorted(left), blank['next_plates'])
        self.press(sorted(right - left)[0], status=409, error='plate_not_allocated')
        self.assertEqual([], blank['impressions'])
        self.assertIn(sorted(left)[0], left)

    def test_four_regions_only_allow_committed_completion(self):
        layout = self.publish('four', FOUR_REGION, [1, 2, 3, 4])
        signed = self.sign('four', layout['issue_id'], {plate: 1 for plate, _ in FOUR_REGION})
        right = set(self.ticket('four', 'right')['plate_ids'])
        self.assertEqual(['G', 'H', 'J', 'K'], sorted(right))
        self.mount_paired('right', 'P2', layout['issue_id'], 'four')
        self.assertEqual(['G', 'H', 'J', 'K'], self.read_sheet('P2')['next_plates'])
        self.press('G', 'P2')
        self.assertEqual(['H'], self.read_sheet('P2')['next_plates'])
        self.press('J', 'P2', status=409, error='region_conflict')
        self.assertEqual(['G'], impression_order(self.read_sheet('P2')))
        self.press('H', 'P2')
        self.assertEqual([], self.read_sheet('P2')['next_plates'])
        product = self.finish('P2')
        self.assertEqual(['G', 'H'], impression_order(product))

    def test_paired_sheet_survives_reopen(self):
        layout = self.publish('two', TWO_REGION, [1, 2])
        signed = self.sign('show', layout['issue_id'], STOCK)
        self.mount_paired('left', 'P1', layout['issue_id'], 'show')
        left = sorted(self.ticket('show', 'left')['plate_ids'])
        single = next(plate for plate in left
                      if any(plate == plate_id for plate_id, _ in TWO_REGION)
                      and len(dict(TWO_REGION)[plate]) == 2)
        first = self.press(single, 'P1')
        self.reopen()
        sheet = self.read_sheet('P1')
        self.assertEqual((signed['pair_id'], [first], []),
                         (sheet['pair_id'], sheet['impressions'], sheet['next_plates']))
        self.assertEqual([single, 'extra'][:1], impression_order(self.read_sheet('P1')))
