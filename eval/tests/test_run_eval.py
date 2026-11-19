import csv
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock


EVAL_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('nl2sql_eval', EVAL_DIR / 'run_eval.py')
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


class EvalScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (EVAL_DIR / 'questions.csv').open(encoding='utf-8-sig', newline='') as source:
            cls.questions = {row['id']: row for row in csv.DictReader(source)}

    def test_deliberate_rejection_is_correct(self):
        for error in (run_eval.LLM_REFUSED, '허용된 조회 뷰만 사용할 수 있습니다.'):
            with self.subTest(error=error):
                api, db = Mock(), Mock()
                api.call.return_value = (422, {'error': error})
                result = run_eval.evaluate(self.questions['Q27'], api, db)
                self.assertEqual((result['status'], result['correct'], result['strict']),
                                 ('rejected_ok', 1, 1))
                db.run.assert_not_called()

    def test_query_execution_failure_is_not_a_correct_rejection(self):
        api, db = Mock(), Mock()
        error = '조회 실행에 실패했습니다. 질문을 구체적으로 바꿔 주세요.'
        api.call.return_value = (422, {'error': error})
        result = run_eval.evaluate(self.questions['Q27'], api, db)
        self.assertEqual((result['status'], result['correct'], result['strict']),
                         ('exec_error', 0, 0))
        self.assertEqual(result['error'], error)
        db.run.assert_not_called()

    def test_answering_a_rejection_question_is_incorrect(self):
        api, db = Mock(), Mock()
        api.call.return_value = (200, {'sql': 'SELECT name FROM public_beans'})
        result = run_eval.evaluate(self.questions['Q27'], api, db)
        self.assertEqual((result['status'], result['correct'], result['strict']),
                         ('answered_should_reject', 0, 0))
        db.run.assert_not_called()

    def test_q09_accepts_both_rounding_precisions(self):
        row = self.questions['Q09']
        one_decimal_sql = row['gold_sql'].replace(
            'ROUND(AVG(price_per_g), 2)', 'ROUND(AVG(price_per_g), 1)')
        self.assertNotEqual(one_decimal_sql, row['gold_sql'])
        self.assertEqual(row['gold_sql_alt'], one_decimal_sql)
        for sql, average in ((row['gold_sql'], 56.95), (one_decimal_sql, 57.0)):
            with self.subTest(average=average):
                api, db = Mock(), Mock()
                api.call.return_value = (200, {'sql': sql})
                db.run.side_effect = lambda query: (
                    ['average'], [[57.0 if query == one_decimal_sql else 56.95]])
                result = run_eval.evaluate(row, api, db)
                self.assertEqual((result['status'], result['correct'], result['strict']),
                                 ('match', 1, 1))

    def test_q09_rejects_an_incorrect_average(self):
        row = self.questions['Q09']
        api, db = Mock(), Mock()
        generated_sql = 'SELECT 57.5 AS average FROM public_beans LIMIT 1'
        api.call.return_value = (200, {'sql': generated_sql})
        db.run.side_effect = lambda query: (['average'], [[
            57.5 if query == generated_sql else 57.0 if query == row['gold_sql_alt'] else 56.95]])
        result = run_eval.evaluate(row, api, db)
        self.assertEqual((result['status'], result['correct'], result['strict']),
                         ('mismatch', 0, 0))

    def test_numeric_tolerance_is_unchanged(self):
        self.assertFalse(run_eval.results_match([[56.95]], [[57.0]], ordered=False))


if __name__ == '__main__':
    unittest.main()
