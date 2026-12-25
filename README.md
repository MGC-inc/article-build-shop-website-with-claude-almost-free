# サイトは毎月お金がかかるものだと思い込んで、年に54万円払っていた

置き場所、データの保存先、ネットショップの三つで月に約44,900円でした。今、その三つの引き落としはもうありません。移した先と、今も残っている費用を書きました。

この記事に合わせて用意したものです。記事:https://ai-sns-site.pages.dev/a/build-shop-website-with-claude-almost-free

## 試す

Claude Code か Codex に、こう頼んでください。

> https://github.com/MGC-inc/article-build-shop-website-with-claude-almost-free を読んで、何ができるか説明してから、例を動かして見せて。

## 入っているもの

| どこ | 何 |
|---|---|
| [`muryou-de-dasu-omise-site/`](muryou-de-dasu-omise-site/) | 決めごとの一枚から、お店のサイトを作って無料で公開する型 |
| [`data/monthly-fee.csv`](data/monthly-fee.csv) | 置き場所、データの保存先、ネットショップの三つを足した月額 |
| [`data/free-messages.csv`](data/free-messages.csv) | ひと月に無料で送れる数 |
| [`sources.md`](sources.md) | 記事に出てきた事実の出典 |

ふだん使っているCLIの一式は [one-chat-kit](https://github.com/MGC-inc/one-chat-kit) にあります。MITライセンス。使ってみて分かったことがあれば、Issues に書いてもらえるとうれしいです。
