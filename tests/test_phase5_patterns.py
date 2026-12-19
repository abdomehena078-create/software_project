"""Focused tests for app configurations, grading strategies, and CSV adaptation."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import models as m
from adapters.csv_adapter import CSVAdapter
from app import create_app
from services.grading_strategies import strategy_for


class AppFactoryTests(unittest.TestCase):
    def test_testing_configuration_uses_its_isolated_database(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'factory-test.sqlite3'
            application = create_app('testing', {'DATABASE': str(database)})
            self.assertTrue(application.config['TESTING'])
            with application.app_context():
                m.init_db(seed=False)
                self.assertEqual(m.query('SELECT COUNT(*) AS total FROM users', one=True)['total'], 0)
            self.assertTrue(database.exists())

    def test_production_requires_a_secret_and_uses_secure_cookies(self):
        with self.assertRaisesRegex(ValueError, 'QUIZ_SESSION_SECRET'):
            create_app('production', {'SECRET_KEY': ''})
        application = create_app('production', {'SECRET_KEY': 'production-secret'})
        self.assertTrue(application.config['SESSION_COOKIE_SECURE'])

    def test_factory_rejects_unknown_configuration_names(self):
        with self.assertRaisesRegex(ValueError, 'Unknown configuration'):
            create_app('staging')

    def test_secure_cookie_environment_override_is_honored(self):
        with patch.dict(os.environ, {'QUIZ_COOKIE_SECURE': '1'}):
            application = create_app('development')
        self.assertTrue(application.config['SESSION_COOKIE_SECURE'])


class GradingStrategyTests(unittest.TestCase):
    def test_single_choice_strategy_requires_exactly_one_correct_answer(self):
        strategy = strategy_for('single')
        self.assertEqual(strategy.score([2], [2], 3), 3.0)
        self.assertEqual(strategy.score([1, 2], [2], 3), 0.0)

    def test_multi_select_strategy_requires_the_exact_distinct_set(self):
        strategy = strategy_for('multi')
        self.assertEqual(strategy.score([1, 3], [3, 1], 4), 4.0)
        self.assertEqual(strategy.score([1, 1, 3], [1, 3], 4), 0.0)

    def test_boolean_strategy_uses_single_selection_rules(self):
        strategy = strategy_for('boolean')
        self.assertEqual(strategy.score([0], [0], 1), 1.0)
        self.assertEqual(strategy.score([], [0], 1), 0.0)

    def test_written_strategy_defers_marking_and_checks_score_bounds(self):
        strategy = strategy_for('written')
        self.assertTrue(strategy.requires_manual_grading)
        self.assertIsNone(strategy.score([], [], 4))
        self.assertEqual(strategy.validate_score('2.5', 4), 2.5)
        with self.assertRaisesRegex(ValueError, 'Score out of range'):
            strategy.validate_score('5', 4)
        with self.assertRaisesRegex(ValueError, 'Enter a valid score'):
            strategy.validate_score('not-a-score', 4)

    def test_unknown_grading_strategy_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported question type'):
            strategy_for('unknown')


class CSVAdapterTests(unittest.TestCase):
    def test_roster_parser_accepts_utf8_bom_and_normalizes_header(self):
        headers, rows = CSVAdapter.parse_roster(b'\xef\xbb\xbfEmail, Full Name\nstudent@demo.edu,Student\n')
        self.assertEqual(headers['email'], 'Email')
        self.assertEqual(rows[0]['Email'], 'student@demo.edu')

    def test_export_adapter_prevents_formula_injection(self):
        output = CSVAdapter.encode(['email', 'name'], [['=1+1', 'Student']])
        self.assertIn("'=1+1", output)
        self.assertIn('Student', output)


if __name__ == '__main__':
    unittest.main()
