from tests.support import WorkshopTests, evidence, hold_request, impression_order
from workshop_http import exchange


class PressTests(WorkshopTests):
    def test_occupied_station_preserves_first_sheet(self):
        layout = self.issue(self.save('classic'))
        binding = self.mount(layout)
        conflict = self.request('press', '/mounts', 409, {
            'station_id': 'S1', 'sheet_id': 'P2', 'issue_id': layout['issue_id'],
        }, 'station_occupied')
        self.assertEqual('P1', conflict['current_sheet'])
        self.request('press', '/sheets/P2', 404, error='sheet_not_found')
        receipt = self.press('A')
        self.assertEqual(binding['issue_id'], receipt['issue_id'])
        self.assertEqual('S1', self.read_sheet()['station_id'])
        self.assertEqual(['A'], impression_order(self.read_sheet()))

    def test_unknown_layout_does_not_mount(self):
        self.request('press', '/mounts', 404, {'station_id': 'S1', 'sheet_id': 'P1', 'issue_id': 99}, 'issue_not_found')
        self.request('press', '/sheets/P1', 404, error='sheet_not_found')
        layout = self.issue(self.save('classic'))
        self.assertEqual('mounted', self.mount(layout)['status'])

    def test_wrong_unload_preserves_both_bindings(self):
        layout = self.issue(self.save('classic'))
        self.mount(layout)
        self.mount(layout, 'P2', 'S2')
        result = self.unload(sheet='P2', status=409, error='wrong_current_sheet')
        self.assertEqual('P1', result['current_sheet'])
        self.assertEqual('mounted', self.read_sheet('P1')['status'])
        self.assertEqual('S2', self.read_sheet('P2')['station_id'])
        self.request('press', '/mounts', 409, {
            'station_id': 'S1', 'sheet_id': 'P3', 'issue_id': layout['issue_id'],
        }, 'station_occupied')
        self.assertEqual('A', self.press('A')['plate_id'])

    def test_unload_preserves_history_and_releases_station(self):
        layout = self.issue(self.save('classic'))
        self.mount(layout)
        first = self.press('A')
        self.assertEqual('unloaded', self.unload()['status'])
        self.press('B', status=409, error='sheet_not_mounted')
        self.request('press', '/mounts', 409, {
            'station_id': 'S2', 'sheet_id': 'P1', 'issue_id': layout['issue_id'],
        }, 'sheet_already_used')
        self.mount(layout, 'P2')
        self.assertEqual([first], self.read_sheet()['impressions'])
        self.assertEqual([], self.read_sheet('P2')['impressions'])
        self.assertEqual(1, self.press('B', 'P2')['sequence'])

    def test_late_advice_is_rechecked(self):
        draft = self.save()
        layout = self.issue(draft)
        self.mount(layout)
        blank = self.advice(layout, 'P1')
        self.assertEqual(['A', 'B', 'C', 'D'], blank['next_plates'])
        self.assertEqual([], self.read_sheet()['impressions'])
        late_a = {'sheet_id': 'P1', 'plate_id': blank['next_plates'][0]}
        old_d = {'sheet_id': 'P1', 'plate_id': blank['next_plates'][-1]}
        base = self.urls['press']
        with hold_request(lambda: exchange(base, '/impressions', late_a)) as (release, response):
            c = self.press('C')
            self.assertEqual(1, c['sequence'])
            release.set()
            status, rejection = response.result(timeout=10)
        self.assertEqual((409, 'region_conflict'), (status, rejection.get('error')))
        self.assertEqual([1], rejection['regions'])
        partial = self.read_sheet()
        self.assertEqual([1, 3], partial['surface']['covered'])
        self.assertEqual([c], partial['impressions'])
        self.assertEqual(['D'], self.advice(layout, 'P1')['next_plates'])
        d = self.request('press', '/impressions', 201, old_d)
        self.assertEqual((2, [2, 4], layout['issue_id']), (d['sequence'], d['regions'], d['issue_id']))
        completed = self.read_sheet()
        self.assertEqual([c, d], completed['impressions'])
        self.assertEqual([1, 2, 3, 4], completed['surface']['covered'])
        archive = self.finish()
        self.assertEqual(layout['issue_id'], archive['issue_id'])
        self.assertEqual(['C', 'D'], impression_order(archive))
        evidence('v5', {'target': draft['target'], 'plates': draft['plates'], 'submissions': ['C', 'A', 'D']},
                 {'after_A': [1, 3], 'late_A': 'region_conflict'},
                 {'after_A': partial['surface']['covered'], 'late_A': rejection['error']},
                 ['C', 'D'], impression_order(archive),
                 ['proof/advice.py', 'press/authorize.py', 'press/impressions.py', 'finish/check.py'],
                 'C covers 1 and 3. A repeats 1. D covers exactly the two remaining regions 2 and 4.')

    def test_alternative_path_uses_frozen_named_covers(self):
        main = self.issue(self.save())
        self.assertEqual(['A', 'B'], main['witness'])
        self.mount(main)
        self.assertEqual([1, 3], self.press('C')['regions'])
        self.assertEqual([2, 4], self.press('D')['regions'])
        self.assertEqual(['C', 'D'], impression_order(self.read_sheet()))
        self.mount(main, 'P2', 'S2')
        start = self.press('D', 'P2')
        self.assertEqual((1, [2, 4]), (start['sequence'], start['regions']))
        altered = self.draft()
        altered['plates'] = [dict(plate, regions=[1]) if plate['plate_id'] == 'C' else plate for plate in altered['plates']]
        changed = self.request('proof', '/revisions', 201, altered)
        alternate = self.issue(changed)
        self.assertEqual(main['witness'], alternate['witness'])
        self.assertEqual(main['target'], alternate['target'])
        self.mount(alternate, 'P3', 'S3')
        self.press('D', 'P3', status=422, error='no_continuation')
        self.assertEqual([], self.read_sheet('P3')['impressions'])

    def test_advice_rejects_sheet_bound_to_another_issue(self):
        layout = self.issue(self.save())
        other = self.issue(self.save('revised'))
        self.mount(layout)
        result = self.request('proof', f"/layouts/{other['issue_id']}/advice?sheet_id=P1", 409,
                              error='sheet_issue_mismatch')
        self.assertEqual(layout['issue_id'], result['sheet_issue_id'])
        self.assertEqual([], self.read_sheet()['impressions'])
        self.assertIn('C', self.advice(layout, 'P1')['next_plates'])

    def test_completed_sheet_has_no_next_advice(self):
        layout = self.issue(self.save('classic'))
        self.mount(layout)
        self.press('A')
        self.press('B')
        advice = self.advice(layout, 'P1')
        self.assertEqual([], advice['next_plates'])
        self.assertEqual([1, 2, 3, 4], advice['covered'])
        self.press('A', status=409, error='region_conflict')
        self.assertEqual(['A', 'B'], impression_order(self.read_sheet()))

    def test_dead_end_leaves_blank(self):
        draft = self.save()
        layout = self.issue(draft)
        self.mount(layout)
        denied = self.press('E', status=422, error='no_continuation')
        self.assertEqual([2, 3], denied['remaining'])
        blank = self.read_sheet()
        self.assertEqual([], blank['surface']['covered'])
        self.assertEqual([], blank['impressions'])
        self.assertEqual(1, self.press('C')['sequence'])
        self.assertEqual(2, self.press('D')['sequence'])
        product = self.finish()
        self.assertEqual(['C', 'D'], impression_order(product))
        evidence('v6', {'target': draft['target'], 'plates': draft['plates'], 'attempt': 'E'},
                 {'remaining_if_pressed': [2, 3], 'impressions': []},
                 {'remaining_if_pressed': denied['remaining'], 'impressions': blank['impressions']},
                 ['C', 'D'], impression_order(product),
                 ['proof/coverage.py', 'press/authorize.py', 'press/impressions.py', 'finish/check.py'],
                 'No named plate lies inside {2,3}. On the unchanged blank sheet C and D give a disjoint full cover.')

    def test_one_plate_can_complete_a_sheet(self):
        layout = self.issue(self.save('full'))
        self.mount(layout)
        receipt = self.press('FULL')
        self.assertEqual((1, [1, 2, 3, 4]), (receipt['sequence'], receipt['regions']))
        self.assertEqual([], self.advice(layout, 'P1')['next_plates'])
        self.assertEqual([receipt], self.finish()['impressions'])
