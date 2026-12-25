# 出典

- 用意その1。ChromeウェブストアでClaudeの拡張機能を入れ、Claudeのアカウントでサインインする。Claudeのアプリでは、設定のコネクタでClaude in Chromeをオンにし、さらにチャットごとにオンにする。有料プランで使える。
  https://support.claude.com/en/articles/12012173-getting-started-with-claude-in-chrome
- 用意その2。Claude Codeなら `claude --chrome` で始め、`/chrome` でつながりを確かめる。ログイン画面や「ロボットではありません」の確認に当たると、止まって人に頼む。
  https://code.claude.com/docs/en/chrome
- Resendを自分のドメインで使う手順: Resendにドメインを足し、出てきたDKIM、SPF、DMARCの記録をCloudflareのDNSに写し、Resendで「Verify DNS Records」を押す。状態がVerifiedになればよい。
  https://raw.githubusercontent.com/cloudflare/cloudflare-docs/production/src/content/docs/workers/tutorials/send-emails-with-resend.mdx
- ResendのAPIキーは「API Keys」の画面で作り、Cloudflareには `npx wrangler secret put RESEND_API_KEY` か、管理画面の「Variables and Secrets」でSecretとして入れる。入れたあとは値が見えなくなる。
  https://raw.githubusercontent.com/cloudflare/cloudflare-docs/production/src/content/docs/workers/configuration/secrets.mdx
- GitHubから送る場合、鍵はリポジトリの「Secrets and variables」→「Actions」→「Secrets」→「New repository secret」に入れる。CLIなら `gh secret set`。
  https://raw.githubusercontent.com/github/docs/main/content/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets.md
- Cloudflareのメールは、受け取りと転送は無料で数の上限がない。無料プランで送れるのは、自分のアカウントで確認ずみのアドレスだけ。ほかの人に送るには有料のWorkers Paidが要る。
  https://raw.githubusercontent.com/cloudflare/cloudflare-docs/production/src/content/docs/email-service/platform/pricing.mdx
- Cloudflare Pagesの確認用（プレビュー）のURLには、はじめからnoindexが付く。`curl -I` で確かめられる。
  https://raw.githubusercontent.com/cloudflare/cloudflare-docs/production/src/content/docs/pages/configuration/preview-deployments.mdx
- D1の無料枠は、読み取り一日500万行、書き込み一日10万行、保存は合計5GB。一日の上限に達すると、料金が増えるのではなく使えなくなる（別の公式ページ d1/faq-pricing で確認ずみ）。
  https://raw.githubusercontent.com/cloudflare/cloudflare-docs/production/src/content/partials/workers/d1-pricing.mdx
- Workersの無料枠は一日10万回で、超えるとエラー1027が返る。回数は世界標準時の0時（日本の朝9時）に戻る。
  https://raw.githubusercontent.com/cloudflare/cloudflare-docs/production/src/content/docs/workers/platform/limits.mdx
- GitHubの予約した仕事は、混む時間に遅れたり、実行されなかったりする。毎時ちょうどは混みやすく、時刻をずらすとよい。
  https://raw.githubusercontent.com/github/docs/main/data/reusables/actions/schedule-delay.md
- Claude in Chromeは、許可の設定にかかわらず、購入や金融取引、アカウント作成、カードや身分証の情報の取り扱いをしない決まり。「Manual」にすると、操作の前に毎回止まって承認を求める。
  https://support.claude.com/en/articles/12902446-claude-in-chrome-permissions-guide
- 公式は、Chromeを動かすときの危険はゼロではないとし、銀行などのアカウントに入れない別のプロフィールを使うようすすめている。
  https://support.claude.com/en/articles/12902428-using-claude-in-chrome-safely
