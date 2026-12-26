"""Offline D3 examples. Never read a delivery or invoke a finalizer."""
import unittest
from unittest.mock import patch

import synthetic_custody as d


class BudgetTests(unittest.TestCase):
    def test_empty_and_repeated_transfer(self):
        desk = d.Desk()
        self.assertEqual(d.measure(desk.image).stored.total(), 0)
        self.assertEqual(d.project(0, 100), 0)
        first = d.fixture('A')
        initial = desk.send(first)
        self.assertGreater(initial.total(), 0)
        self.assertEqual(d.measure(desk.image).stored, initial)
        previous = desk.image
        self.assertEqual(desk.send(d.fixture('A')).total(), 0)
        self.assertIs(desk.image, previous)
        self.assertEqual(desk.sent, initial)

    def test_comparable_totals_and_exact_counts(self):
        for shared in (True, False):
            with self.subTest(shared=shared):
                desk = d.Desk(d.SHARED if shared else d.DISTINCT)
                a, b = [d.fixture(name, shared) for name in 'AB']
                first, second = desk.send(a), desk.send(b)
                sizes = d.measure(desk.image)
                self.assertEqual(sizes.logical.total(), sum(len(data) for _, data in a + b))
                self.assertEqual(sizes.manifests.total(), sum(len(row.encode()) for row, _ in a + b))
                self.assertEqual(sizes.unique.total(), sum(map(len, desk.image.objects.values())))
                self.assertEqual(sizes.index.total(), sum(map(len, desk.image.objects)))
                self.assertEqual(first + second, sizes.stored)
                self.assertEqual(sizes.logical + sizes.manifests, sizes.baseline)
                self.assertEqual(sizes.stored, sizes.unique + sizes.manifests + sizes.index)
                self.assertEqual(desk.peak, sizes.stored + d.source_cost(b))
                self.assertEqual(d.project(2, sizes.stored.total()), 24 * sizes.stored.total())
                self.assertEqual(sizes.baseline.total() > sizes.stored.total(), shared)
                self.assertEqual(len(desk.image.records), 2)
                self.assertEqual(len(desk.image.objects), len(a + b) - (10 if shared else 0))

    def test_small_hand_count_and_cross_scope(self):
        desk = d.Desk()
        a, b = d.fixture('A'), d.fixture('B')
        desk.send(a)
        desk.send(b)
        sizes = d.measure(desk.image)
        self.assertEqual(sizes.logical['stimulus'], 8 * 512)
        self.assertEqual(sizes.unique['stimulus'], 512)
        isolated = d.Desk(d.ISOLATED)
        isolated.send(a)
        isolated.send(d.fixture('B', isolated=True))
        self.assertEqual(d.measure(isolated.image).unique['stimulus'], 1024)

    def test_id_collision_or_bad_bytes_leave_prior_version_intact(self):
        desk = d.Desk()
        batch = d.fixture('A')
        desk.send(batch)
        before = desk.image
        with self.assertRaisesRegex(ValueError, 'identity'):
            desk.send(d.fixture('A', False))
        self.assertIs(desk.image, before)
        row, data = batch[0]
        with self.assertRaisesRegex(ValueError, 'bytes'):
            desk.send(((row, data[:-1] + b'!'),) + batch[1:])
        self.assertIs(desk.image, before)

    def test_duplicate_reference_and_corrupt_existing_object(self):
        batch = d.fixture('A')
        desk = d.Desk()
        with self.assertRaises(ValueError):
            desk.send((batch[1],) + batch[1:])
        desk.send(batch)
        key = next(iter(desk.image.objects))
        desk.image.objects[key] = b'SYNTHETIC-only:wrong'
        with self.assertRaises(ValueError):
            desk.send(batch)
        self.assertEqual(desk.image.objects[key], b'SYNTHETIC-only:wrong')

    def test_guards_before_allocating_or_sending(self):
        with self.assertRaises(ValueError):
            d.payload('test', 10**12)
        for count in (-1, 1000000000, True):
            with self.assertRaises(ValueError):
                d.project(count, 1)
        batch = d.fixture('A')
        for limit in ('WORK_LIMIT', 'STORE_LIMIT'):
            desk = d.Desk()
            with patch.object(d, limit, 32), self.assertRaises(ValueError):
                desk.send(batch)
            self.assertFalse(desk.sent)
            self.assertFalse(desk.image.records)

    def test_repeatable(self):
        self.assertEqual(d.fixture('A'), d.fixture('A'))
        self.assertNotEqual(d.fixture('A'), d.fixture('B'))
        self.assertEqual(d.demonstrate(True), d.demonstrate(True))

    def test_self_consistent_substitution_on_first_transfer(self):
        desk = d.Desk()
        a = list(d.fixture('A'))
        i = next(i for i, (row, _) in enumerate(a) if row.role == 'signature')
        sbom, data = next(item for item in d.fixture('B') if item[0].role == 'sbom')
        a[i] = a[i][0]._replace(digest=sbom.digest), data
        with self.assertRaisesRegex(ValueError, 'identity'):
            desk.send(tuple(a))
        self.assertFalse(desk.image.objects)
        self.assertFalse(desk.sent)
