import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


reader = module('article_context')
rw = module('review_workspace')
RUBRIC = rw.load(ROOT / 'assets/scoring-rubric.json')


def article(text=None):
    text = text if text is not None else ('这是用于分段阅读的正文，明确写出条件和证据。\n' * 200 + '结尾：完整结束。')
    return {'title': '中文测试文章', 'text': text,
            'markdown': '# 正文\n\n' + text + '\n|甲|乙|\n|---|---|\n|1|2|',
            'source': 'https://mp.weixin.qq.com/s/example?private=value',
            'warnings': ['Images require inspection.'],
            'diagnostics': {'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                            'image_count': 1, 'table_count': 1}}


class ArticleContextTests(unittest.TestCase):
    def test_all_parts_reconstruct_both_bodies_without_loss_or_duplication(self):
        saved = article()
        for field in ('text', 'markdown'):
            for size in (256, 777, 5000):
                with self.subTest(field=field, size=size):
                    overview = reader.context(saved, field, size)
                    self.assertNotIn('content', overview)
                    self.assertNotIn('private=value', json.dumps(overview))
                    parts = [reader.context(saved, field, size, n)
                             for n in range(1, overview['total_parts'] + 1)]
                    self.assertEqual(''.join(p['content'] for p in parts), saved[field])
                    self.assertTrue(all(0 < len(p['content']) <= size for p in parts))
                    self.assertEqual([p['start'] for p in parts[1:]], [p['end'] for p in parts[:-1]])
                    self.assertIsNone(parts[-1]['next_part'])
                    self.assertEqual(parts[-1]['end'], len(saved[field]))

    def test_long_unbroken_line_and_trailing_whitespace_survive(self):
        saved = article('字' * 1000 + '😀' * 40 + '\n\n  ')
        count = reader.context(saved, chunk_size=256)['total_parts']
        self.assertEqual(''.join(reader.context(saved, chunk_size=256, part=n)['content']
                                 for n in range(1, count + 1)), saved['text'])

    def test_invalid_parts_and_hash_drift_are_rejected(self):
        for part in (0, -1, 10000, True):
            with self.subTest(part=part), self.assertRaises(ValueError):
                reader.context(article(), part=part)
        for size in (0, 255, 12001):
            with self.subTest(size=size), self.assertRaises(ValueError):
                reader.context(article(), chunk_size=size)
        saved = article()
        saved['text'] += '修改'
        with self.assertRaises(ValueError):
            reader.context(saved)

    def test_image_only_can_be_inspected_but_has_no_text_parts(self):
        saved = article('')
        self.assertEqual(reader.context(saved)['total_parts'], 0)
        with self.assertRaises(ValueError):
            reader.context(saved, part=1)
        self.assertIn('content', reader.context(saved, field='markdown', part=1))

    def test_cli_works_from_another_directory_with_unicode_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '中文 文章.json'
            path.write_text(json.dumps(article(), ensure_ascii=False), encoding='utf-8-sig')
            command = [sys.executable, '-X', 'utf8', '-B', str(ROOT / 'scripts/article_context.py'),
                       '--article', str(path), '--chunk-size', '256']
            inspected = subprocess.run(command, cwd=tmp, capture_output=True, encoding='utf-8')
            self.assertEqual(inspected.returncode, 0, inspected.stderr)
            self.assertNotIn('content', json.loads(inspected.stdout))
            read = subprocess.run(command + ['--part', '1'], cwd=tmp, capture_output=True, encoding='utf-8')
            self.assertEqual(read.returncode, 0, read.stderr)
            self.assertEqual(json.loads(read.stdout)['content'], article()['text'][:json.loads(read.stdout)['end']])
            path.write_text('{broken', encoding='utf-8')
            failed = subprocess.run(command, cwd=tmp, capture_output=True, encoding='utf-8')
            self.assertEqual(failed.returncode, 2)
            self.assertNotIn(str(path), failed.stderr)
            self.assertNotIn('{broken', failed.stderr)


class ReviewDraftTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.errors = io.StringIO()
        stack = contextlib.ExitStack()
        stack.enter_context(contextlib.redirect_stdout(self.output))
        stack.enter_context(contextlib.redirect_stderr(self.errors))
        self.addCleanup(stack.close)

    def test_draft_to_record_preserves_history_and_reports_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / '点评 记录'
            saved = article()
            article_path = root / '文章.json'
            article_path.write_text(json.dumps(saved), encoding='utf-8')
            draft_path = workspace / '新点评.json'
            command = ['--workspace', str(workspace), 'draft', '--article', str(article_path),
                       '--article-type', 'opinion', '--output', str(draft_path)]
            self.assertEqual(rw.main(command), 0, self.errors.getvalue())
            state_path = workspace / 'review-state.json'
            before = state_path.read_bytes()
            draft = rw.load(draft_path)
            self.assertEqual(draft['article_text_sha256'], saved['diagnostics']['text_sha256'])
            self.assertEqual(draft['coverage'], '')
            self.assertTrue(all(value is None for value in draft['scores'].values()))
            record_cmd = ['--workspace', str(workspace), 'record', '--article', str(article_path),
                          '--review', str(draft_path)]
            self.assertEqual(rw.main(record_cmd), 2)
            self.assertEqual(state_path.read_bytes(), before)
            self.assertEqual(rw.main(command), 2)  # Never overwrite an existing draft.
            self.assertEqual(state_path.read_bytes(), before)
            draft.update(coverage='full_text_reviewed', summary='摘要', evaluation='评价',
                         takeaways='收获', verdict='判断', verification_limits='仅核对正文')
            for key in draft['scores']:
                draft['scores'][key] = 3
                draft['reasons'][key] = '正文明确条件及依据'
                draft['evidence'][key] = ['明确写出条件和证据']
            draft_path.write_text(json.dumps(draft), encoding='utf-8')
            self.assertEqual(rw.main(record_cmd), 0, self.errors.getvalue())
            self.assertEqual(rw.main(record_cmd), 0)
            state = rw.load(state_path)
            self.assertEqual(len(state['reviews']), 1)
            self.assertEqual(state['reviews'][0]['total'], 15)
            self.output.truncate(0)
            self.output.seek(0)
            command[-1] = str(workspace / '再次点评.json')
            self.assertEqual(rw.main(command), 0)
            status = json.loads(self.output.getvalue())['status']
            self.assertEqual(status['already_recorded_review_id'], state['reviews'][0]['id'])
            self.assertEqual(status['total_commentary'], 1)

    def test_sync_uses_current_profile_and_refuses_divergence_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = article()
            path = root / 'article.json'
            path.write_text(json.dumps(saved), encoding='utf-8')
            state = rw.initial_state(copy.deepcopy(RUBRIC))
            (root / 'review-state.json').write_text(json.dumps(state), encoding='utf-8')
            base = state['profiles'][0]
            candidate = {**base, 'version': 2, 'parent': rw.digest(base), 'guidance': ['说明当前核验边界。']}
            command = ['--workspace', str(root), 'draft', '--article', str(path), '--output', str(root / 'draft.json')]
            with patch.object(rw, 'published_profiles', return_value=[base, candidate]):
                self.assertEqual(rw.main(command), 0)
            self.assertEqual(rw.load(root / 'draft.json')['profile_sha256'], rw.digest(candidate))
            self.assertEqual(rw.load(root / 'review-state.json')['reviews'], [])
            before = (root / 'review-state.json').read_bytes()
            command[-1] = str(root / 'divergent.json')
            self.assertEqual(rw.main(command), 2)
            self.assertFalse(Path(command[-1]).exists())
            self.assertEqual((root / 'review-state.json').read_bytes(), before)

    def test_invalid_inputs_leave_existing_state_and_output_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rw.main(['--workspace', str(root), 'init'])
            state_path = root / 'review-state.json'
            before = state_path.read_bytes()
            for saved in (article(''), {'title': '只有标题'}, [], {**article(), 'diagnostics': {'text_sha256': 'wrong'}}):
                path = root / 'article.json'
                path.write_text(json.dumps(saved), encoding='utf-8')
                command = ['--workspace', str(root), 'draft', '--article', str(path), '--output', str(root / 'draft.json')]
                self.assertEqual(rw.main(command), 2)
                self.assertFalse((root / 'draft.json').exists())
                self.assertEqual(state_path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
