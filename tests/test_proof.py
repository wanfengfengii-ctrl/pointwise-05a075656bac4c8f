from tests.support import WorkshopTests, evidence


class ProofTests(WorkshopTests):
    def test_issue_exact_classic_and_advice(self):
        draft = self.save('classic')
        layout = self.issue(draft)
        self.assertEqual(draft['revision_id'], layout['revision_id'])
        self.assertEqual([1, 2, 3, 4], layout['target'])
        self.assertEqual([{'plate_id': 'A', 'regions': [1, 2]}, {'plate_id': 'B', 'regions': [3, 4]}], layout['plates'])
        self.assertEqual(['A', 'B'], layout['witness'])
        fetched = self.request('proof', f"/layouts/{layout['issue_id']}", 200)
        self.assertEqual(layout, fetched)
        advice = self.advice(layout)
        self.assertEqual({'issue_id': layout['issue_id'], 'sheet_id': None, 'covered': [], 'next_plates': ['A', 'B']}, advice)
        evidence('v1', self.draft('classic'), ['A', 'B'], fetched['witness'], ['A', 'B'], advice['next_plates'],
                 ['proof/coverage.py', 'proof/issue.py', 'proof/delivery.py', 'proof/advice.py'],
                 'A covers 1,2 and B covers 3,4. Either can start and their disjoint union covers the target.')

    def test_duplicate_rejected_preserves_current_and_original(self):
        original = self.save('classic')
        revised = self.draft('classic')
        revised['plates'] = [{'plate_id': 'A', 'regions': [1, 2]}, {'plate_id': 'A', 'regions': [3, 4]}]
        result = self.request('proof', '/revisions', 400, revised, 'duplicate_plate')
        self.assertEqual('A', result['plate_id'])
        self.assertNotIn('revision_id', result)
        current = self.request('proof', '/artworks/river/current', 200)
        self.assertEqual(original['revision_id'], current['revision_id'])
        self.assertEqual(['A', 'B'], self.issue(original)['witness'])

    def test_region_validation_and_normalization(self):
        normalized = self.request('proof', '/revisions', 201, {
            'artwork_id': 'river', 'target': [4, 2, 1, 4, 3],
            'plates': [{'plate_id': 'A', 'regions': [4, 1, 2, 3, 1]}],
        })
        self.assertEqual([1, 2, 3, 4], normalized['target'])
        self.assertEqual([1, 2, 3, 4], normalized['plates'][0]['regions'])
        invalid = [([], 'invalid_region_set'), ([True], 'invalid_region'), ([1.0], 'invalid_region'),
                   (['1'], 'invalid_region'), ([0], 'invalid_region'), ([17], 'invalid_region')]
        for value, code in invalid:
            for field in ('target', 'regions'):
                with self.subTest(value=value, field=field):
                    draft = self.draft('classic')
                    if field == 'target':
                        draft['target'] = value
                    else:
                        draft['plates'] = [{'plate_id': 'A', 'regions': value}]
                    rejected = self.request('proof', '/revisions', 400, draft, code)
                    self.assertNotIn('revision_id', rejected)
        current = self.request('proof', '/artworks/river/current', 200)
        self.assertEqual(normalized['revision_id'], current['revision_id'])
        self.assertEqual(['A'], self.issue(normalized)['witness'])
        boundary = self.request('proof', '/revisions', 201, {
            'artwork_id': 'bounds', 'target': [16], 'plates': [{'plate_id': 'Last', 'regions': [16]}],
        })
        self.assertEqual(['Last'], self.issue(boundary)['witness'])

    def test_historical_revision_issues_with_original_definition(self):
        original = self.save('classic')
        new = self.save('revised')
        self.assertNotEqual(original['revision_id'], new['revision_id'])
        old_layout = self.issue(original)
        new_layout = self.issue(new)
        self.assertNotEqual(old_layout['issue_id'], new_layout['issue_id'])
        self.assertEqual(original['revision_id'], old_layout['revision_id'])
        self.assertEqual(self.draft('classic')['plates'], old_layout['plates'])
        self.assertEqual(['A', 'B'], self.advice(old_layout)['next_plates'])
        self.assertEqual(self.draft('revised')['plates'], new_layout['plates'])
        self.assertEqual(['F', 'G'], self.advice(new_layout)['next_plates'])
        self.assertEqual(new['revision_id'], self.request('proof', '/artworks/river/current', 200)['revision_id'])

    def test_union_is_not_enough_to_issue(self):
        revision = self.save('unissuable')
        result = self.request('proof', '/layouts', 422, {'revision_id': revision['revision_id']}, 'no_exact_cover')
        self.assertNotIn('issue_id', result)
        missing = self.request('proof', '/layouts/1', 404, error='issue_not_found')
        control = self.issue(self.save('classic', 'control'))
        self.assertEqual(['A', 'B'], control['witness'])
        evidence('v3', self.draft('unissuable'), 'no_exact_cover', result['error'], 'issue_not_found', missing['error'],
                 ['proof/coverage.py', 'proof/issue.py', 'proof/repository.py'],
                 'Each single plate is incomplete. Taking both repeats regions 2 and 3.')

    def test_missing_revision_does_not_issue(self):
        result = self.request('proof', '/layouts', 404, {'revision_id': 20}, 'revision_not_found')
        self.assertNotIn('issue_id', result)
        self.request('proof', '/layouts/1', 404, error='issue_not_found')
        self.assertEqual(['A', 'B'], self.issue(self.save('classic'))['witness'])
