import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import mise


class MiseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.plan_path = self.base / 'kimegoto.json'
        self.out = self.base / 'dekita'
        self.public = self.out / 'public'
        (self.base / 'isu.svg').write_bytes((mise.HERE / 'isu.svg').read_bytes())
        # 読者が kimegoto.json を書きかえてもテストが変わらないよう、ここで決めごとを作る
        self.plan = {
            '公開の名前': 'ki-no-isu', '本番のURL': '', 'お店の名前': '木の椅子の店',
            '見出し': '高さを1cmずつ選べる木の椅子', '説明': '座る人に合わせて作ります。',
            '主役の絵': 'isu.svg', '絵の説明': '木の椅子',
            '主役の色': '#7a4522', '背景の色': '#ffffff',
            '画面': [{'見出し': '脚を締め直します', '文': '長く使えます。'}],
            '問い合わせ': {'LINE': 'https://lin.ee/example'},
            '売る': {}, '特商法': {},
            'プライバシー': {'集めるもの': '名前と連絡先', '使い道': '返事をするため'},
        }
        self.calls = []

    def fake_run(self, command, cwd=None):
        self.calls.append((command, cwd))
        return SimpleNamespace(returncode=0)

    def command(self, *args, run=None, which=lambda name: '/fake/npx'):
        self.plan_path.write_text(json.dumps(self.plan, ensure_ascii=False), encoding='utf-8')
        return self.raw(*args, run=run, which=which)

    def raw(self, *args, run=None, which=lambda name: '/fake/npx'):
        screen = io.StringIO()
        with contextlib.redirect_stdout(screen), contextlib.redirect_stderr(screen):
            code = mise.main(list(args) + ['--plan', str(self.plan_path), '--out', str(self.out)],
                             run=run or self.fake_run, which=which)
        return code, screen.getvalue()

    def page(self, name='index.html'):
        return (self.public / name).read_text(encoding='utf-8')

    def test_make_then_check_passes(self):
        self.assertEqual(self.command('make')[0], 0)
        self.assertEqual(mise.check(self.public), ([], []))
        self.assertIn('https://lin.ee/example', self.page())
        self.assertIn('https://ki-no-isu.pages.dev/privacy', self.page('sitemap.xml'))
        self.assertFalse((self.public / 'tokushoho.html').exists())

    def test_sample_shop_is_not_published(self):
        self.plan['お店の名前'] = '木の椅子の店（見本）'
        self.plan['問い合わせ'] = {}
        self.command('make')
        code, screen = self.command('publish', '--send')
        self.assertEqual(code, 1)
        self.assertIn('（見本）', screen)
        self.assertIn('問い合わせ先が一つもありません', screen)
        self.assertEqual(self.calls, [])

    def test_publish_sends_nothing_by_default(self):
        self.command('make')
        code, screen = self.command('publish')
        self.assertEqual(code, 0)
        self.assertIn('まだどこにも送っていません', screen)
        self.assertEqual(self.calls, [])

    def test_first_publish_creates_then_deploys(self):
        self.command('make')
        self.assertEqual(self.command('publish', '--send', '--first')[0], 0)
        create, deploy = self.calls
        self.assertIn('create', create[0])
        self.assertEqual(deploy[0][3:], ['pages', 'deploy', 'public', '--project-name',
                                         'ki-no-isu', '--branch', 'main'])
        self.assertEqual(deploy[1], str(self.out))

    def test_failed_publish_says_what_to_do(self):
        self.command('make')
        code, screen = self.command('publish', '--send',
                                    run=lambda *a, **k: SimpleNamespace(returncode=1))
        self.assertEqual(code, 1)
        self.assertIn('npx wrangler login', screen)
        self.assertNotIn('公開しました', screen)

    def test_publish_without_node(self):
        self.command('make')
        code, screen = self.command('publish', '--send', which=lambda name: None)
        self.assertEqual(code, 1)
        self.assertIn('Node.js', screen)

    def test_noindex_and_robots_stop_publish(self):
        self.command('make')
        text = self.page().replace('<head>', '<head><meta name="robots" content="noindex">')
        (self.public / 'index.html').write_text(text, encoding='utf-8')
        (self.public / 'robots.txt').write_text('User-agent: *\nDisallow: /\n', encoding='utf-8')
        code, screen = self.command('publish', '--send')
        self.assertEqual(code, 1)
        self.assertIn('noindex', screen)
        self.assertIn('robots.txt', screen)
        self.assertEqual(self.calls, [])

    def test_broken_link_and_heading_break_are_found(self):
        self.command('make')
        text = self.page().replace('</h1>', '<br></h1><a href="nai.html">ない</a>')
        (self.public / 'index.html').write_text(text, encoding='utf-8')
        problems = ' '.join(mise.check(self.public)[0])
        self.assertIn('nai.html', problems)
        self.assertIn('手で入れた改行', problems)

    def test_selling_needs_law_page_filled(self):
        self.plan['売る'] = {'商品': '木の椅子', '支払いリンク': 'https://buy.stripe.com/test_example'}
        self.command('make')
        self.assertIn('tokushoho.html に【未記入】', ' '.join(mise.check(self.public)[0]))
        self.plan['特商法'] = {name: '書きました' for name in mise.LAW}
        self.command('make')
        problems, notes = mise.check(self.public)
        self.assertEqual(problems, [])
        self.assertIn('テスト用', notes[0])
        self.assertIn('tokushoho.html', self.page())

    def test_law_page_goes_away_when_not_selling(self):
        self.plan['売る'] = {'商品': '木の椅子', '支払いリンク': 'https://buy.stripe.com/example'}
        self.command('make')
        self.assertTrue((self.public / 'tokushoho.html').exists())
        self.plan['売る'] = {}
        self.command('make')
        self.assertFalse((self.public / 'tokushoho.html').exists())

    def test_hand_edits_are_kept_without_force(self):
        self.command('make')
        (self.public / 'index.html').write_text('手で直した', encoding='utf-8')
        code, screen = self.command('make')
        self.assertEqual(code, 1)
        self.assertIn('--force', screen)
        self.assertEqual(self.page(), '手で直した')
        self.assertEqual(self.command('make', '--force')[0], 0)
        self.assertIn('<h1>', self.page())

    def test_words_are_escaped(self):
        self.plan['見出し'] = '<script>1</script>'
        self.command('make')
        self.assertNotIn('<script>', self.page())

    def test_mistakes_in_plan_are_explained(self):
        for key, value, hint in [
            ('公開の名前', '木の椅子', '英小文字'),
            ('主役の色', '茶色', '#7a4522'),
            ('背景の色', '#000000', 'ごく明るい色'),
            ('主役の絵', 'nai.png', '見つかりません'),
            ('見出し', '', '空です'),
            ('問い合わせ', {'LINE': 'http://example.com'}, '友だち追加'),
        ]:
            with self.subTest(key=key):
                before = self.plan[key]
                self.plan[key] = value
                code, screen = self.command('make')
                self.plan[key] = before
                self.assertEqual(code, 1)
                self.assertIn(hint, screen)

    def test_broken_json_tells_the_line(self):
        self.plan_path.write_text('{\n"公開の名前" "a"\n}', encoding='utf-8')
        code, screen = self.raw('make')
        self.assertEqual(code, 1)
        self.assertIn('2 行目', screen)

    def test_check_before_make(self):
        code, screen = self.command('check')
        self.assertEqual(code, 1)
        self.assertIn('make', screen)

    def test_unknown_command_shows_usage(self):
        code, screen = self.command('koukai')
        self.assertEqual(code, 1)
        self.assertIn('使い方', screen)


if __name__ == '__main__':
    unittest.main()
