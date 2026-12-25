---
layout: home
title: eLabFTW を Python で操作する toolkit
description: 電子実験ノート eLabFTW を Python から操作する、非公式の toolkit の説明書。実験ノートの作成・検索、添付ファイル、メタデータ、MaiML の書き出し、AI（MCP サーバー）との連携を説明します。

hero:
  name: elabftw-toolkit
  text: eLabFTW API ワークフロー自動化
  tagline: 実験ノート・研究データ管理を Python から簡潔に操作するための非公式 toolkit
  image:
    src: /hero.svg
    alt: elabftw-toolkit
  actions:
    - theme: brand
      text: はじめての方へ
      link: /guide/first-steps
    - theme: alt
      text: レシピ集
      link: /recipes/create-per-measurement
    - theme: alt
      text: 利用者ガイド
      link: /manual/01

features:
  - icon: 🔗
    title: API client wrapper
    details: eLabFTW API client の作成・接続確認・チーム/カテゴリ/ステータス ID の取得を簡潔に行えます。
    link: /manual/01
    linkText: 1. はじめに
  - icon: 🧪
    title: Experiment / Resource 操作
    details: template を使った作成・検索・項目の更新・タグ・link・Steps など定型操作をワンライナーで実行できます。
    link: /manual/04
    linkText: 4. 作成とテンプレート
  - icon: 🗂️
    title: metadata・項目
    details: 項目（extra_fields）を dict のように読み書きできます。構造化メタデータとの使い分けも説明しています。
    link: /guide/metadata
    linkText: metadata の全体像
  - icon: 📁
    title: ファイル・画像・Export
    details: 添付ファイルの upload / download / delete、本文への画像の追加、zip 一括保存、PDF / ELN / JSON での書き出しに対応しています。
    link: /manual/05
    linkText: 5. 添付ファイルと画像
  - icon: 🔒
    title: Permissions / Lock
    details: 閲覧・編集権限を User Group やユーザー単位で設定でき、lock / unlock / timestamp 操作も行えます。
    link: /manual/07
    linkText: 7. 権限
  - icon: 📊
    title: HTML テーブル
    details: 実験データの表を Python dict や DataFrame からワンライナーで書き込み・更新できます。
    link: /manual/09
    linkText: 9. HTML の表と Steps
  - icon: 🛡️
    title: 安全に書き込む
    details: 書き込まずに試す（dry_run）、スキーマでの確認、二重登録の防止、変更した人の記録ができます。
    link: /manual/15
    linkText: 15. 確かめと計画
  - icon: 📤
    title: MaiML 連携
    details: eLabFTW の項目と添付ファイルから、MaiML（JIS K 0200）のファイルを作って受け渡せます。
    link: /guide/maiml
    linkText: MaiML 連携のしくみ
  - icon: 💬
    title: AI とのやりとりを残す
    details: Claude・ChatGPT・Codex・Gemini などとの会話（文章・表・プロット）を、実験ノートの本文の末尾に読みやすく追記できます。
    link: /manual/18
    linkText: AI とのやりとりを残す
  - icon: 🖥️
    title: コマンドライン・AI から使う
    details: MCP サーバーで Claude などの AI から読み書きでき、MaiML や BENTEN のメタデータの確かめはコマンド 1 行でできます。
    link: /manual/01#コマンドラインから使う
    linkText: コマンドラインから使う
---

## インストール

```bash
python -m pip install elabftw-toolkit
```

[PyPI](https://pypi.org/project/elabftw-toolkit/) ・ [GitHub](https://github.com/jasri-jp/elabftw-toolkit) ・ Python 3.10 以上。MaiML・MCP サーバー・BENTEN のメタデータを使う場合は [1. はじめに](/manual/01#インストール) を見てください。
