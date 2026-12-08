# elabftw-toolkit で作業するエージェントへ

人向けの説明は README.md と docs/（日本語は docs/ja、英語は docs/en）。ここには、作業するときに守ることだけを書く。

## 変えたら流す

- 試験は `python -m pytest -q`（`tests/live` は本物の eLabFTW に繋ぐので、ふだんは流さない）。
  手元では conda env `elabftw` の Python を使う。`markdown-it-py` などの依存が要るので、
  新しい env では `pip install -e ".[maiml,mcp,benten]" pytest` を先にする（GitHub Actions も同じ）。
- push の前に `.githooks/pre-push` が、見張り（下）と試験を流す。クローンごとに一度、フックの頭に書いた
  `git config core.hooksPath .githooks` と `git config toolkit.python <Python のパス>` をする。
- MCP の道具を足す・引数を変えるときは、道具の定義を直す。引数の確かめと一覧はこの定義から作る。
- 確かめられることは、動かして確かめてから「できた」と言う。確かめていないことは、そう書く。

## 版を上げる（リリース）

1. 版の番号を 3 か所で上げる: `pyproject.toml` の `version`、`docs/en/01_getting_started.md` と
   `docs/ja/01_はじめに.md` の `elabftw-toolkit==x.y.z`。
2. コミット「release: x.y.z（変わったことを一言）」。本文に変わったことを箇条書きで。
3. 注釈付きのタグ: `git tag -a vx.y.z -m "x.y.z（一言）"`。main とタグを push する。
4. タグの push で `.github/workflows/publish.yml` が試験（Python 3.10・3.13）→ ビルド → PyPI への公開をする。
   Actions が通ったのを確かめてから、GitHub のリリースを日本語で作る。

## コミット

- **`git add -A`・`git commit -a` は使わない**。自分が変えたファイルだけを名前で add する。
- GitHub で公開しているので、秘密の値（eLabFTW の API キー・`.env`）や、個人のホームのパス・所内の IP アドレスを書かない。
  `tests/test_no_leaks.py` が見張る。例のパスは `C:/Users/you/...` のように書く。

## 置き場所の決まり

- G: ドライブ（Google ドライブ）の上の作業ツリーでは、ドライブがファイルの時刻・大きさを揺らすので、
  `git merge`・`git rebase`・ブランチの切り替えが「変更あり」と言われて止まることがある。
  そういう作業は一時フォルダにクローンしてそこで行い、push してから G: の方を合わせる。

## 書き方

- 文書・コメント・コミットのメッセージは日本語（docs/en は英語）。短い文で、専門用語には一言の説明を添える。
