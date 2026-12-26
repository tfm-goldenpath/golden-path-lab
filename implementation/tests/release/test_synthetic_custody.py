"""Offline D3 examples. Never read a delivery or invoke a finalizer."""
from datetime import datetime, timedelta, timezone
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
        self.assertEqual(d.drill(True), d.drill(True))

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


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.desk = d.Desk()
        self.a, self.b = d.SUBJECTS
        self.now = datetime(2024, 2, 29, 13, 30, tzinfo=timezone.utc)
        self.due = datetime(2025, 2, 28, 13, 30, tzinfo=timezone.utc)
        self.addCleanup(self.desk.close)

    def both(self):
        self.desk.send(d.fixture('A'))
        self.desk.send(d.fixture('B'))

    def test_isolated_restore_without_source_and_no_authority(self):
        desk = self.desk
        self.both()
        destination = desk.image
        expected = dict(zip(d.SUBJECTS, d.SHARED))
        copies = []

        def inspect_copy(image):
            self.assertIsNot(image, destination)
            self.assertEqual(image, destination)
            for key, data in image.objects.items():
                self.assertIsNot(data, destination.objects[key])
            for subject, lines in image.records.items():
                for x, y in zip(lines, destination.records[subject]):
                    self.assertIsNot(x, y)
            copies.append(image)
            image.records.clear()
            image.objects.clear()

        with patch.object(d, 'fixture', side_effect=AssertionError), patch.object(d, 'discard', inspect_copy):
            report = desk.review(self.now)
        self.assertEqual(copies, [d.Image({}, {})])
        self.assertEqual(report, {s: {'allow': 'PASS', 'deny': 'POLICY_REJECTED', 'fault': 'ERROR',
                                      'later': 'NOT_EXECUTED'} for s in d.SUBJECTS})
        self.assertEqual(desk.received, d.verify(destination, expected).stored)
        self.assertEqual(desk.peak.total(), 2 * desk.received.total())
        self.assertEqual(set(desk.confirmed), set(d.SUBJECTS))
        self.assertEqual(desk.confirmed[self.a].root, expected[self.a])

    def test_empty_destination(self):
        with self.assertRaises(ValueError):
            self.desk.review(self.now)
        self.assertFalse(self.desk.confirmed)
        self.both()
        self.desk.image = d.Image({}, {})
        with self.assertRaises(ValueError):
            self.desk.review(self.now)
        self.assertFalse(self.desk.confirmed)

    def test_partial_transfer_charges_every_byte_and_blocks_retirement(self):
        desk = self.desk
        initial = desk.send(d.fixture('A'))
        desk.review(self.now)
        with self.assertRaisesRegex(ValueError, 'partial'):
            desk.send(d.fixture('B'), cut_after=100)
        self.assertEqual(desk.sent.total(), initial.total() + 100)
        self.assertEqual(set(desk.image.records), {self.a})
        self.assertEqual(set(desk.confirmed), {self.a})
        for operation in (lambda: desk.review(self.due), lambda: desk.send(d.fixture('A')),
                          lambda: desk.expiry(self.a, self.due, approve=self.a)):
            with self.assertRaises(ValueError):
                operation()
        self.assertTrue(desk.send(d.fixture('B')))
        self.assertEqual(desk.sent.total(), d.measure(desk.image).stored.total() + 100)
        desk.review(self.due)
        self.assertEqual(desk.confirmed[self.a].when, self.now)
        self.assertEqual(desk.confirmed[self.b].when, self.due)

    def test_corrupt_destination_blocks_even_idempotent_offer(self):
        self.both()
        image = self.desk.image
        key = next(iter(image.objects))
        image.objects[key] = image.objects[key][:-1]
        with self.assertRaises(ValueError):
            self.desk.send(d.fixture('A'))
        self.assertIs(self.desk.image, image)
        self.assertFalse(self.desk.confirmed)

    def test_destination_verification_failure_and_retry(self):
        desk = self.desk
        check = d.verify

        def reject_nonempty(image, roots):
            if image.records:
                raise ValueError('bad destination')
            return check(image, roots)

        with patch.object(d, 'verify', reject_nonempty), self.assertRaisesRegex(ValueError, 'bad destination'):
            desk.send(d.fixture('A'))
        self.assertFalse(desk.image.records)
        self.assertFalse(desk.confirmed)
        self.assertGreater(desk.sent.total(), 0)
        charged = desk.sent.copy()
        self.assertEqual(desk.send(d.fixture('A')), charged)
        self.assertEqual(desk.sent, charged + charged)
        desk.review(self.now)

    def test_missing_extra_duplicate_truncated_and_cross_candidate_rows(self):
        self.both()
        image = self.desk.image
        records, objects = image.records.copy(), image.objects.copy()
        key = next(iter(objects))
        lines = records[self.a]
        for damaged in (
            d.Image(records, {k: v for k, v in objects.items() if k != key}),
            d.Image(records, {**objects, key: objects[key][:-1]}),
            d.Image(records, {**objects, b'surprise': b'unknown'}),
            d.Image({**records, self.a: lines + lines[:1]}, objects),
            d.Image({**records, self.a: lines[1:2] + lines[1:]}, objects),
            d.Image({**records, self.a: records[self.b]}, objects),
            d.Image({**records, self.a: lines[:-1]}, objects),
            d.Image({**records, 'extra': lines}, objects),
        ):
            self.desk.image = damaged
            with self.assertRaises(ValueError):
                self.desk.review(self.now)
            self.assertFalse(self.desk.confirmed)

    def test_altered_original_and_matching_manifest_fail_external_expectation(self):
        for role, case in [('trace', 'subject'), ('signature', 'subject'), ('sbom', 'subject'),
                           ('provenance', 'subject'), ('results', 'subject'),
                           ('original', 'deny'), ('original', 'fault'), ('original', 'later')]:
            with self.subTest(role=role, case=case):
                desk = d.Desk()
                desk.send(d.fixture('A'))
                image = desk.image
                lines = list(image.records[self.a])
                i, row = next((i, r) for i, r in enumerate(d.rows(self.a, tuple(lines)))
                              if r.role == role and r.case == case)
                data = image.objects.pop(row.key())
                if role == 'signature':
                    data = next(v for r, v in d.fixture('B') if r.role == 'sbom')
                else:
                    data = data.replace(b'no inference', b'no safeguard')
                    data = data[:-1] + b'!'
                changed = row._replace(digest=d.sha(data), size=len(data))
                lines[i] = changed.encode()
                image.records[self.a] = tuple(lines)
                image.objects[changed.key()] = data
                d.measure(image)  # internally consistent, including all new sizes and hashes
                with self.assertRaisesRegex(ValueError, 'inventory'):
                    desk.review(self.now)
                self.assertFalse(desk.confirmed)
                desk.close()

    def test_conclusion_cannot_be_promoted_or_omitted(self):
        self.both()
        lines = self.desk.image.records[self.a]
        self.desk.image.records[self.a] = tuple(line.replace(b'POLICY_REJECTED', b'PASS') for line in lines)
        with self.assertRaises(ValueError):
            self.desk.review(self.now)

    def test_restore_failure_and_cleanup_failure_never_confirm(self):
        self.both()
        desk = self.desk
        with self.assertRaisesRegex(ValueError, 'partial'):
            desk.review(self.now, cut_after=123)
        self.assertEqual(desk.received.total(), 123)
        self.assertFalse(desk.confirmed)
        with patch.object(d, 'discard', side_effect=RuntimeError('cleanup')), self.assertRaises(RuntimeError):
            desk.review(self.now)
        self.assertFalse(desk.confirmed)
        desk.review(self.now)
        with self.assertRaises(ValueError):
            desk.review(self.due, cut_after=0)
        with self.assertRaises(ValueError):
            desk.expiry(self.a, self.due, approve=self.a)

    def test_calendar_boundary_retention_hold_and_explicit_release(self):
        desk = self.desk
        self.both()
        desk.review(self.now)
        before = desk.image
        with self.assertRaises(ValueError):
            desk.expiry(self.a, self.due - timedelta(microseconds=1), approve=self.a)
        estimate = desk.expiry(self.a, self.due)
        self.assertIs(before, desk.image)
        desk.holds.add(self.b)
        with self.assertRaises(ValueError):
            desk.expiry(self.b, self.due, approve=self.b)
        with self.assertRaises(ValueError):
            desk.expiry(self.a, self.due, approve=self.b)
        self.assertEqual(estimate, desk.expiry(self.a, self.due, approve=self.a))
        self.assertFalse(desk.expiry(self.a, self.due, approve=self.a))
        with self.assertRaises(ValueError):
            desk.send(d.fixture('A'))
        self.assertEqual(d.measure(before).stored, d.measure(desk.image).stored + estimate)
        self.assertEqual(len(desk.image.objects), 15)
        self.assertEqual(set(desk.review(self.due)), {self.b})
        desk.holds.remove(self.b)
        desk.expiry(self.b, self.due, approve=self.b)
        self.assertEqual(desk.image, d.Image({}, {}))

    def test_month_end_clock_and_stale_or_ambiguous_retirement(self):
        end = datetime(2023, 1, 31, 23, 59, tzinfo=timezone.utc)
        self.assertEqual(d.anniversary(end), end.replace(year=2024))
        self.assertEqual(d.anniversary(self.now), self.due)
        for invalid in (end.replace(tzinfo=None), '2025', end.astimezone(timezone(timedelta(hours=2)))):
            with self.assertRaises(ValueError):
                d.anniversary(invalid)
        self.both()
        self.desk.review(self.now)
        before = self.desk.image
        before.records[self.b] = before.records[self.a]
        with self.assertRaises(ValueError):
            self.desk.expiry(self.a, self.due, approve=self.a)
        self.assertIs(before, self.desk.image)

    def test_no_external_io_or_persistence(self):
        with patch('builtins.open', side_effect=AssertionError), patch('io.open', side_effect=AssertionError), \
                patch('os.open', side_effect=AssertionError), patch('socket.socket', side_effect=AssertionError), \
                patch('subprocess.Popen', side_effect=AssertionError):
            for shared in (True, False):
                self.assertEqual(d.drill(shared), d.drill(shared))

    def test_partial_peak_counts_only_copied_bytes(self):
        desk = self.desk
        batch = d.fixture('A')
        with self.assertRaises(ValueError):
            desk.send(batch, cut_after=0)
        self.assertEqual(desk.peak, d.source_cost(batch))
        self.assertEqual(desk.sent.total(), 0)
        self.both()
        peak = desk.peak.copy()
        with self.assertRaises(ValueError):
            desk.review(self.now, cut_after=100)
        self.assertEqual(desk.peak, peak)

    def test_expiry_cannot_predate_a_later_confirmation(self):
        desk = self.desk
        later = self.due + timedelta(days=1)
        desk.send(d.fixture('A'))
        desk.review(self.now)
        desk.send(d.fixture('B'))
        desk.review(later)
        with self.assertRaises(ValueError):
            desk.expiry(self.a, self.due, approve=self.a)
        desk.expiry(self.a, later, approve=self.a)
        with self.assertRaises(ValueError):
            desk.expiry(self.a, None, approve=self.a)
        with self.assertRaises(ValueError):
            desk.expiry(self.b, later, approve=self.b)
        self.assertEqual(set(desk.review(later)), {self.b})

    def test_receiver_corruption_and_silent_cleanup_failure(self):
        self.both()
        desk = self.desk
        with patch.object(d, 'discard', return_value=None), self.assertRaises(ValueError):
            desk.review(self.now)
        self.assertFalse(desk.confirmed)
        copy = d.Transfer.copy

        def break_one(transfer, role, data):
            received = copy(transfer, role, data)
            if role == 'results' and received.startswith(d.MARK.encode()) and len(received) == 256:
                return received[:-1] + b'!'
            return received

        with patch.object(d.Transfer, 'copy', break_one), self.assertRaises(ValueError):
            desk.review(self.now)
        self.assertFalse(desk.confirmed)
        desk.review(self.now)

    def test_interruption_during_increment_and_failed_recheck_block_expiry(self):
        desk = self.desk
        desk.send(d.fixture('A'))
        desk.review(self.now)
        with patch.object(d.Transfer, 'copy', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            desk.send(d.fixture('B'))
        with self.assertRaises(ValueError):
            desk.expiry(self.a, self.due, approve=self.a)
        desk.send(d.fixture('B'))
        desk.review(self.now)
        with self.assertRaises(ValueError):
            desk.send(d.fixture('A', False))
        with self.assertRaises(ValueError):
            desk.expiry(self.a, self.due, approve=self.a)
        desk.review(self.due)
        self.assertEqual(desk.confirmed[self.a].when, self.now)

    def test_final_accounting_and_closure(self):
        for shared, stored, saved in [(True, 13974, 2654), (False, 19688, -3060)]:
            summary = d.drill(shared)
            self.assertEqual(summary['stored'].total(), stored)
            self.assertEqual(summary['baseline'].total() - stored, saved)
            self.assertEqual(summary['first'] + summary['incremental'] + summary['repeat']
                             + summary['partial'], summary['sent'])
            self.assertEqual(summary['heldRecovery'], summary['retained'])
            self.assertEqual(summary['stored'] + summary['remaining'], d.QUOTA)
            self.assertEqual(summary['stored'], summary['recovery'])
        self.both()
        self.desk.close()
        self.assertEqual(self.desk.image, d.Image({}, {}))
        with self.assertRaises(ValueError):
            self.desk.send(d.fixture('A'))
