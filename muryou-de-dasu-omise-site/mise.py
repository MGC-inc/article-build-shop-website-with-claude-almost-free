#!/usr/bin/env python3
'''決めごとの一枚からお店のサイトを作り、調べて、Cloudflare Pagesに公開する。'''
import argparse
import functools
import hashlib
import html
import http.server
import json
import re
import shutil
import subprocess
import sys
import webbrowser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
EMPTY = '【未記入】'
SAMPLE = '（見本）'
MAX_FILES = 20000
MAX_BYTES = 25 * 1024 * 1024
IMAGE_TYPES = ('.svg', '.png', '.jpg', '.jpeg', '.webp')
LAW = ['売る人の名前', '住所', '電話番号', '値段', '送料',
       '支払いの方法と時期', '届く時期', '返品の決まり']

USAGE = '''使い方：python3 mise.py 命令

  make      決めごとからページを作る（--force で手の直しも上書き）
  preview   パソコンの中だけで開いて見る（--port 番号）
  check     公開の前に調べる
  publish   公開の命令を見せる。どこにも送らない
            --send   本当に公開する
            --first  初めての公開のとき、--send と一緒に付ける

  --plan ファイル   別の決めごとを使う（はじめは kimegoto.json）
  --out フォルダ    別の所に作る（はじめは dekita）'''

CSS = '''* { box-sizing: border-box; }
body { margin: 0; background: BACK; color: #222; line-height: 1.8;
  font-family: system-ui, -apple-system, 'Hiragino Sans', 'Yu Gothic', sans-serif; }
h1, h2, h3 {
  word-break: auto-phrase;
  text-wrap: balance;
}
h1 { font-size: clamp(1.8rem, 5vw, 3.2rem); line-height: 1.4; margin: 0 0 1rem; }
h2 { font-size: clamp(1.5rem, 4vw, 2.4rem); line-height: 1.5; margin: 0 0 1rem; }
a { color: inherit; }
img { max-width: 100%; }
header { display: flex; justify-content: space-between; align-items: center;
  gap: 1rem; padding: 1rem 5vw; }
header > a:first-child { font-weight: bold; text-decoration: none; }
.button { display: inline-block; background: MAIN; color: ONMAIN; padding: .7rem 1.3rem;
  border-radius: 999px; text-decoration: none; font-weight: bold; margin: .3rem .3rem .3rem 0; }
section { min-height: 80vh; padding: 3rem 5vw; display: flex; flex-direction: column;
  justify-content: center; max-width: 72rem; margin: auto; }
section p { max-width: 40rem; margin: 0 0 1rem; }
.hero { display: grid; grid-template-columns: 1fr 1fr; align-items: center; gap: 2rem; }
.hero img { width: 100%; max-height: 75vh; object-fit: contain; }
.small { font-size: .9rem; }
.paper { display: block; min-height: 0; max-width: 48rem; }
dt { font-weight: bold; margin-top: 1.2rem; }
dd { margin: 0; white-space: pre-line; }
footer { padding: 2rem 5vw; border-top: 1px solid #ddd; }
footer a { margin-right: 1.2rem; }
@media (max-width: 700px) { .hero { grid-template-columns: 1fr; } }
'''


class Stop(Exception):
    '''使う人に、次にすることを伝えて止まる。'''


# ---- 決めごとを読む ----

def get(plan, *keys):
    value = plan
    for key in keys:
        if value == '':
            return ''
        if not isinstance(value, dict):
            raise Stop(f'「{keys[0]}」の形がくずれています。もとの kimegoto.json と見比べてください。')
        value = value.get(key, '')
    if not isinstance(value, str):
        raise Stop(f'「{keys[-1]}」は、" " で囲んだ文章にしてください。')
    return value.strip()


def luminance(color):
    parts = []
    for start in (1, 3, 5):
        c = int(color[start:start + 2], 16) / 255
        parts.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def load(path):
    try:
        plan = json.loads(path.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        raise Stop(f'決めごとのファイル {path.name} が見つかりません。mise.py と同じフォルダに置いてください。')
    except UnicodeDecodeError:
        raise Stop(f'{path.name} の文字が読めません。文字コードをUTF-8にして保存し直してください。')
    except json.JSONDecodeError as error:
        raise Stop(f'{path.name} の {error.lineno} 行目あたりが読めません。'
                   'その行か一つ上の行で、" や , が抜けていないか見てください。')
    if not isinstance(plan, dict):
        raise Stop(f'{path.name} は、全体を {{ }} で囲んだ形にしてください。')

    for key in ('公開の名前', 'お店の名前', '見出し', '説明', '主役の絵', '絵の説明'):
        if not get(plan, key):
            raise Stop(f'「{key}」が空です。{path.name} に書いてください。')
    if not re.fullmatch('[a-z0-9]([a-z0-9-]{0,56}[a-z0-9])?', get(plan, '公開の名前')):
        raise Stop('「公開の名前」は、英小文字、数字、ハイフンだけで58文字までにしてください。例：ki-no-isu')
    for key in ('主役の色', '背景の色'):
        if not re.fullmatch('#[0-9a-fA-F]{6}', get(plan, key)):
            raise Stop(f'「{key}」は #7a4522 のような、# と六文字の形で書いてください。')
    if luminance(get(plan, '背景の色')) < 0.8:
        raise Stop('「背景の色」が濃すぎます。白（#ffffff）か、ごく明るい色にしてください。')

    url = get(plan, '本番のURL')
    if url and not re.fullmatch('https://[A-Za-z0-9.-]+/?', url):
        raise Stop('「本番のURL」は https://名前.pages.dev のように、ドメインまでを書いてください。')
    line = get(plan, '問い合わせ', 'LINE')
    if line and not re.match('https://(lin[.]ee|line[.]me|([a-z0-9-]+[.])+line[.]me)/', line):
        raise Stop('「LINE」には、友だち追加のリンク（https://lin.ee/ などで始まるもの）を入れてください。')
    mail = get(plan, '問い合わせ', 'メール')
    if mail and not re.fullmatch('[^@ ?&]+@[^@ ?&]+[.][^@ ?&]+', mail):
        raise Stop('「メール」の書き方を見直してください。@ の前と後ろの両方が要ります。')
    phone = get(plan, '問い合わせ', '電話')
    if phone and not re.fullmatch('[+]?[0-9-]+', phone):
        raise Stop('「電話」は、半角の数字とハイフンだけで書いてください。')
    pay = get(plan, '売る', '支払いリンク')
    if pay and not pay.startswith('https://buy.stripe.com/'):
        raise Stop('「支払いリンク」には、Stripeで作った https://buy.stripe.com/ で始まるリンクを入れてください。')
    if pay and not get(plan, '売る', '商品'):
        raise Stop('支払いリンクがあるのに「商品」が空です。何を売るのかを書いてください。')

    screens = plan.get('画面', [])
    if not isinstance(screens, list):
        raise Stop('「画面」は [ ] で囲んで、見出しと文の組を並べてください。')
    for number, screen in enumerate(screens, 1):
        if not isinstance(screen, dict) or not get(screen, '見出し') or not get(screen, '文'):
            raise Stop(f'「画面」の {number} 番目に、「見出し」と「文」の両方を書いてください。')
    return plan


# ---- ページを作る ----

def site_url(plan):
    return (get(plan, '本番のURL') or f"https://{get(plan, '公開の名前')}.pages.dev").rstrip('/')


def page_path(rel):
    '''Cloudflare Pagesで開くときのURLの後ろの部分。'''
    if rel == 'index.html' or rel.endswith('/index.html'):
        return '/' + rel[:-len('index.html')]
    return '/' + rel[:-len('.html')]


def shell(plan, rel, title, description, body):
    e = html.escape
    shop = e(get(plan, 'お店の名前'))
    law = '<a href="tokushoho.html">特定商取引法に基づく表記</a>' if get(plan, '売る', '支払いリンク') else ''
    return f'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{e(site_url(plan) + page_path(rel))}">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header><a href="index.html">{shop}</a><a class="button" href="index.html#contact">問い合わせ</a></header>
<main>
{body}
</main>
<footer><a href="privacy.html">プライバシーポリシー</a>{law}<p class="small">{shop}</p></footer>
</body>
</html>
'''


def contact_buttons(plan):
    e = html.escape
    line, mail, phone = (get(plan, '問い合わせ', key) for key in ('LINE', 'メール', '電話'))
    parts = []
    if line:
        parts.append(f'<a class="button" href="{e(line)}">LINEで聞く</a>')
    if mail:
        parts.append(f'<a class="button" href="mailto:{e(mail)}">メールを書く</a>')
    if phone:
        parts.append(f'<a class="button" href="tel:{e(phone)}">電話をかける</a>')
    text = '<p>' + ''.join(parts) + '</p>' if parts else f'<p>{EMPTY}</p>'
    hours = get(plan, '問い合わせ', '受付時間')
    return text + (f'<p>受付時間：{e(hours)}</p>' if hours else '')


def build(plan, base):
    '''作るファイルを、名前と中身の組で返す。まだ書きこまない。'''
    e = html.escape
    shop = get(plan, 'お店の名前')
    image = (base / get(plan, '主役の絵')).resolve()
    if base.resolve() not in image.parents or not image.is_file():
        raise Stop('「主役の絵」のファイルが見つかりません。決めごとと同じフォルダに画像を置いて、その名前を書いてください。')
    if image.suffix.lower() not in IMAGE_TYPES:
        raise Stop('「主役の絵」は、svg、png、jpg、webp のどれかにしてください。')
    image_name = 'shuyaku' + image.suffix.lower()

    pay = get(plan, '売る', '支払いリンク')
    order = ''
    if pay:
        order = (f'<p><a class="button" href="{e(pay)}">{e(get(plan, "売る", "商品"))}を注文する</a></p>'
                 '<p class="small"><a href="tokushoho.html">特定商取引法に基づく表記</a></p>')
    sections = [f'<section class="hero"><div><h1>{e(get(plan, "見出し"))}</h1>'
                f'<p>{e(get(plan, "説明"))}</p>{order}</div>'
                f'<img src="{image_name}" alt="{e(get(plan, "絵の説明"))}"></section>']
    for screen in plan.get('画面', []):
        sections.append(f'<section><h2>{e(get(screen, "見出し"))}</h2><p>{e(get(screen, "文"))}</p></section>')
    sections.append(f'<section id="contact"><h2>{e(shop)}に聞く</h2>{contact_buttons(plan)}'
                    '<p class="small"><a href="privacy.html">教えていただいた情報の使い方</a></p></section>')

    def paper(title, items):
        rows = ''.join(f'<dt>{e(name)}</dt><dd>{e(value or EMPTY)}</dd>' for name, value in items)
        return f'<section class="paper"><h1>{e(title)}</h1><dl>{rows}</dl></section>'

    privacy = paper('プライバシーポリシー', [
        ('集めるもの', get(plan, 'プライバシー', '集めるもの')),
        ('使い道', get(plan, 'プライバシー', '使い道')),
    ]) + f'<section class="paper"><h2>この件の問い合わせ先</h2>{contact_buttons(plan)}</section>'

    pages = {
        'index.html': shell(plan, 'index.html', f"{shop}｜{get(plan, '見出し')}",
                            get(plan, '説明'), '\n'.join(sections)),
        'privacy.html': shell(plan, 'privacy.html', f'プライバシーポリシー｜{shop}',
                              f'{shop}が集める情報と、その使い道', privacy),
    }
    if pay:
        law = paper('特定商取引法に基づく表記', [(name, get(plan, '特商法', name)) for name in LAW])
        pages['tokushoho.html'] = shell(plan, 'tokushoho.html', f'特定商取引法に基づく表記｜{shop}',
                                        f'{shop}で買うときの値段、支払い、返品の決まり', law)

    url = site_url(plan)
    locs = ''.join(f'<url><loc>{e(url + page_path(rel))}</loc></url>' for rel in pages)
    main_color = get(plan, '主役の色')
    on_main = '#ffffff' if luminance(main_color) < 0.18 else '#111111'
    pages['sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>'
                            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                            f'{locs}</urlset>')
    pages['robots.txt'] = f'User-agent: *\nAllow: /\nSitemap: {url}/sitemap.xml\n'
    pages['style.css'] = (CSS.replace('ONMAIN', on_main).replace('MAIN', main_color)
                          .replace('BACK', get(plan, '背景の色')))
    files = {rel: text.encode('utf-8') for rel, text in pages.items()}
    files[image_name] = image.read_bytes()
    return files


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make(plan_path, out, force=False):
    files = build(load(plan_path), plan_path.parent)
    public = out / 'public'
    record = out / 'tsukutta.json'
    try:
        old = json.loads(record.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        old = {}
    edited = []
    for rel in sorted(set(old) | set(files)):
        path = public / rel
        if path.is_file():
            now = digest(path.read_bytes())
            if now != old.get(rel) and now != digest(files.get(rel, b'')):
                edited.append(rel)
    if edited and not force:
        raise Stop('手で直したファイルがあります：' + '、'.join(edited) + '\n'
                   '上書きせずに止まりました。直しを捨ててよいときだけ、make に --force を付けてください。')
    public.mkdir(parents=True, exist_ok=True)
    for rel in set(old) - set(files):
        if (public / rel).is_file():
            (public / rel).unlink()
    for rel, data in files.items():
        (public / rel).write_bytes(data)
    record.write_text(json.dumps({rel: digest(data) for rel, data in files.items()}, indent=1),
                      encoding='utf-8')
    return public


# ---- 公開の前に調べる ----

class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.files, self.no_alt = [], [], []
        self.noindex = self.broken_heading = False
        self.h1 = 0
        self.title = ''
        self.inside = ''
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or '' for key, value in attrs}
        if tag in ('title', 'h1', 'h2', 'h3'):
            self.inside = tag
            self.h1 += tag == 'h1'
        elif tag == 'br' and self.inside in ('h1', 'h2', 'h3'):
            self.broken_heading = True
        elif tag == 'a' and attrs.get('href'):
            self.links.append(attrs['href'])
        elif tag == 'img':
            self.files.append(attrs.get('src', ''))
            if not attrs.get('alt'):
                self.no_alt.append(attrs.get('src', ''))
        elif tag == 'link' and attrs.get('rel') == 'stylesheet':
            self.files.append(attrs.get('href', ''))
        elif tag == 'meta' and attrs.get('name', '').lower() in ('robots', 'googlebot'):
            if 'noindex' in attrs.get('content', '').lower():
                self.noindex = True

    def handle_endtag(self, tag):
        if tag == self.inside:
            self.inside = ''

    def handle_data(self, data):
        if self.inside == 'title':
            self.title += data


def exists(public, page, link):
    '''サイトの中のリンクなら、行き先のファイルがあるか。外へのリンクは見ない。'''
    parts = urlsplit(link)
    if parts.scheme or parts.netloc or not parts.path:
        return True
    start = public if parts.path.startswith('/') else page.parent
    target = start / parts.path.lstrip('/')
    if target.is_dir():
        target = target / 'index.html'
    return target.is_file() or target.with_name(target.name + '.html').is_file()


def read(path):
    return path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''


def check(public):
    '''直さないと公開できない所と、知っておく所を返す。'''
    if not (public / 'index.html').is_file():
        raise Stop('まだページがありません。先に python3 mise.py make を動かしてください。')
    problems, notes = [], []
    files = [path for path in public.rglob('*') if path.is_file()]
    if len(files) > MAX_FILES:
        problems.append(f'ファイルが {len(files)} 個あります。無料の範囲は2万個までなので、減らしてください。')
    for path in files:
        if path.stat().st_size > MAX_BYTES:
            problems.append(f'{path.name} が25MBを超えています。小さくしてください。')

    locs = re.findall('<loc>(.*?)</loc>', read(public / 'sitemap.xml'))
    listed = {urlsplit(html.unescape(loc)).path or '/' for loc in locs}
    contact = False
    for path in sorted(public.rglob('*.html')):
        rel = path.relative_to(public).as_posix()
        text = read(path)
        page = Page(text)
        if page.noindex:
            problems.append(f'{rel} に noindex（検索に出さない印）が残っています。消してください。')
        if not page.title.strip():
            problems.append(f'{rel} に題名（title）がありません。')
        if page.h1 != 1:
            problems.append(f'{rel} の大見出し（h1）が {page.h1} 個です。一つにしてください。')
        if page.broken_heading:
            problems.append(f'{rel} の見出しに、手で入れた改行（br）があります。消してください。')
        if EMPTY in text:
            problems.append(f'{rel} に{EMPTY}の所があります。kimegoto.json に書いてください。')
        if SAMPLE in text:
            problems.append(f'{rel} に「{SAMPLE}」が残っています。自分の店の言葉に書きかえてください。')
        for link in page.links + page.files:
            if not exists(public, path, link):
                problems.append(f'{rel} にある {link} の行き先がありません。')
        for src in page.no_alt:
            problems.append(f'{rel} の画像 {src} に、絵の説明（alt）がありません。')
        if rel != '404.html' and page_path(rel) not in listed:
            problems.append(f'{rel} がサイトマップ（sitemap.xml）に入っていません。')

        names = {urlsplit(link).path.lstrip('/').replace('.html', '') for link in page.links}
        if rel == 'index.html' and 'privacy' not in names:
            problems.append('トップから、プライバシーポリシーが開けません。リンクを付けてください。')
        pays = [link for link in page.links if link.startswith('https://buy.stripe.com/')]
        if pays and 'tokushoho' not in names:
            problems.append(f'{rel} に支払いのボタンがあるのに、特定商取引法に基づく表記が開けません。')
        if any(link.startswith('https://buy.stripe.com/test_') for link in pays):
            notes.append('支払いリンクはテスト用です。本当に売り始める前に、本番のリンクに替えてください。')
        if any(link.startswith(('mailto:', 'tel:', 'https://lin.ee/')) or 'line.me/' in link
               for link in page.links):
            contact = True
    if not contact:
        problems.append('問い合わせ先が一つもありません。LINE、メール、電話のどれかを書いてください。')

    if any(re.fullmatch('disallow:[ ]*/[*]?', line.split('#')[0].strip().lower())
           for line in read(public / 'robots.txt').splitlines()):
        problems.append('robots.txt が検索のロボットを全部止めています。「Disallow: /」の行を消してください。')
    if 'noindex' in read(public / '_headers').lower():
        problems.append('_headers に noindex が残っています。消してください。')
    styles = ''.join(read(path) for path in files if path.suffix == '.css')
    if 'auto-phrase' not in styles or 'balance' not in styles:
        problems.append('見出しの改行を整える設定（word-break: auto-phrase と text-wrap: balance）がありません。')
    return problems, notes


def report(public):
    problems, notes = check(public)
    if problems:
        print(f'直す所が {len(problems)} 個あります。')
        for problem in problems:
            print('□ ' + problem)
        print('kimegoto.json を直したら、python3 mise.py make をしてから、もう一度調べてください。')
    else:
        print('この道具で調べられる所は、全部通りました。')
        print('自分の目で見る所：題名に変な言葉がないか、スマホの幅で変な改行や顔の切れがないか、'
              '問い合わせのボタンを押して開くか。')
    for note in notes:
        print('お知らせ：' + note)
    return not problems


# ---- 見る、公開する ----

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def preview(public, port):
    if not (public / 'index.html').is_file():
        raise Stop('まだページがありません。先に python3 mise.py make を動かしてください。')
    handler = functools.partial(Quiet, directory=str(public))
    try:
        server = http.server.ThreadingHTTPServer(('127.0.0.1', port), handler)
    except (OSError, OverflowError):
        raise Stop(f'{port} 番は使えませんでした。--port 8010 のように、番号を変えてください。')
    address = f'http://127.0.0.1:{server.server_address[1]}/'
    print(f'{address} を開きます。見えるのはこのパソコンだけです。')
    print('止めるときは、Controlキーを押しながらCを押してください。')
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('止めました。')
    finally:
        server.server_close()


def publish(out, name, send, first, run, which):
    if not report(out / 'public'):
        print('公開はしていません。')
        return 1
    commands = []
    if first:
        commands.append(['pages', 'project', 'create', name, '--production-branch', 'main'])
    commands.append(['pages', 'deploy', 'public', '--project-name', name, '--branch', 'main'])
    if not send:
        print('公開するときに動かす命令です。まだどこにも送っていません。')
        for command in commands:
            print('  npx --yes wrangler ' + ' '.join(command))
        print('公開するなら --send を付けてください。初めてのときは --first も付けます。')
        return 0
    npx = which('npx')
    if not npx:
        raise Stop('公開にはNode.jsが要ります。Node.jsを入れてから、npx wrangler login でサインインし、もう一度試してください。')
    for command in commands:
        if run([npx, '--yes', 'wrangler'] + command, cwd=str(out)).returncode != 0:
            raise Stop('Cloudflareの道具が途中で止まりました。上に出た理由を見てください。\n'
                       '・サインインがまだなら：npx wrangler login\n'
                       '・初めて公開するなら：--first を付ける\n'
                       '・同じ名前をもう作ってあるなら：--first を外す')
    print('公開しました。上に出たURLを、自分のスマホでも開いて見てください。')
    print(f'本番のURLが https://{name}.pages.dev と違うときは、kimegoto.json の「本番のURL」に書いて、'
          'make と publish --send をもう一度してください。')
    return 0


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop('命令を読み取れませんでした。\n\n' + USAGE)


def main(argv=None, run=subprocess.run, which=shutil.which):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or '-h' in argv or '--help' in argv:
        print(USAGE)
        return 0
    parser = Parser(add_help=False, allow_abbrev=False)
    parser.add_argument('command', choices=['make', 'preview', 'check', 'publish'])
    parser.add_argument('--plan', type=Path, default=HERE / 'kimegoto.json')
    parser.add_argument('--out', type=Path, default=HERE / 'dekita')
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--send', action='store_true')
    parser.add_argument('--first', action='store_true')
    try:
        args = parser.parse_args(argv)
        public = args.out / 'public'
        if args.command == 'make':
            make(args.plan, args.out, args.force)
            print(f'ページを作りました：{public}')
            print('次は python3 mise.py preview で見てください。')
        elif args.command == 'preview':
            preview(public, args.port)
        elif args.command == 'check':
            return 0 if report(public) else 1
        else:
            name = get(load(args.plan), '公開の名前')
            return publish(args.out, name, args.send, args.first, run, which)
    except Stop as stop:
        print(stop, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
