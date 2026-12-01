from tests.support import WorkshopTests, evidence, impression_order


class FinishTests(WorkshopTests):
    def test_unfinished_can_be_printed_then_archived(self):
        layout = self.issue(self.save())
        self.mount(layout)
        c = self.press('C')
        denial = self.finish(status=409, error='unfinished')
        self.assertEqual([2, 4], denial['remaining'])
        self.assertNotIn('product_id', denial)
        missing = self.request('finish', '/products/1', 404, error='product_not_found')
        self.assertEqual([c], self.read_sheet()['impressions'])
        d = self.press('D')
        product = self.finish()
        self.assertEqual(layout['issue_id'], product['issue_id'])
        self.assertEqual([c, d], product['impressions'])
        collected = self.product(product['product_id'])
        self.assertEqual(product, collected)
        evidence('v7', {'target': layout['target'], 'first_impression': c},
                 {'remaining': [2, 4], 'archive': 'product_not_found'},
                 {'remaining': denial['remaining'], 'archive': missing['error']},
                 ['C', 'D'], impression_order(collected),
                 ['press/http.py', 'finish/check.py', 'finish/issue.py', 'finish/repository.py'],
                 'C alone leaves 2 and 4 untouched. D inks those two once, so the archive can record C then D.')

    def test_repeat_finish_returns_original_product(self):
        layout = self.issue(self.save('classic'))
        self.mount(layout)
        self.press('A')
        self.press('B')
        first = self.finish()
        self.assertEqual(first, self.finish(status=200))
        self.assertEqual(first, self.product(first['product_id']))
        self.request('finish', f"/products/{first['product_id'] + 1}", 404, error='product_not_found')

    def test_collect_original_after_new_revision_and_reopen(self):
        original = self.issue(self.save('classic'))
        self.mount(original)
        a, b = self.press('A'), self.press('B')
        product = self.finish()
        revised = self.issue(self.save('revised'))
        self.assertNotEqual(original['issue_id'], revised['issue_id'])
        self.unload()
        self.reopen()
        collected = self.product(product['product_id'])
        self.assertEqual(product, collected)
        self.assertEqual(original['issue_id'], collected['issue_id'])
        self.assertEqual([a, b], collected['impressions'])
        evidence('v8', {'original_issue': original['issue_id'], 'revised_issue': revised['issue_id'], 'pressed': ['A', 'B']},
                 ['A', 'B'], impression_order(product),
                 {'issue_id': original['issue_id'], 'order': ['A', 'B']},
                 {'issue_id': collected['issue_id'], 'order': impression_order(collected)},
                 ['proof/repository.py', 'press/impressions.py', 'finish/repository.py', 'finish/lookup.py'],
                 'The two actual receipts record sequence 1 for A and 2 for B under the first issue.')

    def test_reissue_while_mounted_preserves_original_printing(self):
        original = self.issue(self.save())
        self.mount(original)
        c = self.press('C')
        revised = self.issue(self.save('revised'))
        self.assertEqual(['F', 'G'], self.advice(revised)['next_plates'])
        self.assertEqual(['D'], self.advice(original, 'P1')['next_plates'])
        self.press('F', status=404, error='plate_not_found')
        d = self.press('D')
        self.assertEqual(original['issue_id'], d['issue_id'])
        product = self.finish()
        self.assertEqual(original['issue_id'], product['issue_id'])
        self.assertEqual([c, d], product['impressions'])

    def test_reverse_actual_order_survives_reopen(self):
        original = self.issue(self.save('classic'))
        self.mount(original)
        b = self.press('B')
        a = self.press('A')
        self.assertEqual((1, 2), (b['sequence'], a['sequence']))
        product = self.finish()
        self.issue(self.save('revised'))
        self.reopen()
        collected = self.product(product['product_id'])
        self.assertEqual(original['issue_id'], collected['issue_id'])
        self.assertEqual([(1, 'B'), (2, 'A')], [(row['sequence'], row['plate_id']) for row in collected['impressions']])
        self.assertEqual([b, a], collected['impressions'])

    def test_unknown_product(self):
        result = self.request('finish', '/products/99', 404, error='product_not_found')
        self.assertEqual(99, result['product_id'])

    def test_restart_keeps_edits_and_partial_in_progress(self):
        original = self.issue(self.save('classic'))
        self.mount(original)
        a = self.press('A')
        new_revision = self.save('revised')
        new_layout = self.issue(new_revision)
        self.reopen()
        current = self.request('proof', '/artworks/river/current', 200)
        self.assertEqual(new_revision['revision_id'], current['revision_id'])
        self.assertEqual(original, self.request('proof', f"/layouts/{original['issue_id']}", 200))
        self.assertEqual(new_layout, self.request('proof', f"/layouts/{new_layout['issue_id']}", 200))
        self.assertEqual([a], self.read_sheet()['impressions'])
        self.request('press', '/mounts', 409, {'station_id': 'S1', 'sheet_id': 'P2', 'issue_id': new_layout['issue_id']},
                     'station_occupied')
        self.assertEqual(['B'], self.advice(original, 'P1')['next_plates'])
        b = self.press('B')
        self.assertEqual(2, b['sequence'])
        self.assertEqual([a, b], self.finish()['impressions'])
