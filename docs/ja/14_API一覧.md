# 14. API 一覧

よく使う呼び出しの一覧です。使い方の説明は各ページを見てください。Experiment と Resource item でほとんど同じ名前の method があります（表では `elab.experiments.entry(experiment_id)` / `elab.items.entry(item_id)` と書き分けています）。

## client wrapper

| 呼び出し | 内容 |
| --- | --- |
| `elabftw_toolkit.client(team_name, host_url=None, api_key=None, *, key_file=None, verify_ssl=False, check=False)` | eLabFTW API client wrapper を作成する |
| `elab.api_client` | 内部の `elabapi_python.ApiClient` を取得する property |
| `elab.team_id` | client 作成時に指定した team の ID を取得する property |
| `elab.check_connection()` | API 接続を確認する |
| `elab.get(path, **params)` / `elab.patch(path, body)` | API v2 をそのまま呼ぶ（JSON を返す） |
| `elab.entry(kind, id)` | kind を文字列で指定して entry を取得する |
| `elab.permission_base` | permissions の基本権限定数を取得する namespace |
| `elabftw_toolkit.extra_fields(entry)` / `extra_field_units(entry)` / `metadata_of(entry)` | 取得済みの entry（dict）から項目の値・単位・metadata を読む |
| `elabftw_toolkit.make_experiment_title(proposal_id=, sample_context=)` | `<proposal_id>-<sample_context>` 形式の title を作る |

## ID・一覧取得

| 呼び出し | 内容 |
| --- | --- |
| `elab.teams.list()` | team 一覧を `DataFrame` として取得する |
| `elab.teams.id(team_name)` | team 名から team ID を取得する |
| `elab.teams.current_id()` | client 作成時に指定した team の ID を取得する |
| `elab.experiments.categories.list()` | Experiment category 一覧を取得する |
| `elab.experiments.categories.id(category_name)` | Experiment category 名から ID を取得する |
| `elab.experiments.statuses.list()` | Experiment status 一覧を取得する |
| `elab.experiments.statuses.id(status_name)` | Experiment status 名から ID を取得する |
| `elab.items.categories.list()` | Resource item category 一覧を取得する |
| `elab.items.categories.id(category_name)` | Resource item category 名から ID を取得する |
| `elab.items.statuses.list()` | Resource item status 一覧を取得する |
| `elab.items.statuses.id(status_name)` | Resource item status 名から ID を取得する |

## templates / experiments / items

| 呼び出し | 内容 |
| --- | --- |
| `elab.experiments.templates.list()` | Experiment template 一覧を取得する |
| `elab.experiments.templates.id(template_name)` | template 名から ID を取得する |
| `elab.experiments.templates.entry(template_id)` | template ID から template 本体を取得する |
| `elab.experiments.templates.raw(template_id)` | template の raw entity を取得する |
| `elab.experiments.templates.check(template)` | template 本文と metadata を確認表示する |
| `elab.experiments.templates.prepare_metadata(...)` | template metadata を新規 Experiment 用に整形する |
| `elab.items.templates.list()` | Resource item template / item type 一覧を取得する |
| `elab.items.templates.id(template_name)` | Resource item template / item type 名から ID を取得する |
| `elab.items.templates.entry(template_id)` | Resource item template / item type 情報を取得する |
| `elab.items.templates.raw(template_id)` | Resource item template / item type 情報を取得する |
| `elab.experiments.list()` | 実験ノート一覧を `DataFrame` で取得する |
| `elab.experiments.all(full=False, cache_dir=None, category_title=None)` | 実験ノートを API の JSON（dict）のリストで取得する |
| `elab.experiments.latest_id()` | 最新の実験ノート ID を取得する |
| `elab.experiments.init(..., tags=...)` | 実験ノートを作成し、必要に応じてタグも初期化する |
| `elab.experiments.find(title, ...)` | title 完全一致で実験ノートを検索する |
| `elab.experiments.entry(experiment_id).category()` | 実験ノートの category ID と title を取得する |
| `elab.experiments.entry(experiment_id).category_id()` | 実験ノートの category ID を取得する |
| `elab.experiments.entry(experiment_id).category_title()` | 実験ノートの category title を取得する |
| `elab.experiments.entry(experiment_id).set_category(...)` | 実験ノートの category を ID または title で更新する |
| `elab.experiments.entry(experiment_id).status()` | 実験ノートの status ID と title を取得する |
| `elab.experiments.entry(experiment_id).status_id()` | 実験ノートの status ID を取得する |
| `elab.experiments.entry(experiment_id).status_title()` | 実験ノートの status title を取得する |
| `elab.experiments.entry(experiment_id).set_status(...)` | 実験ノートの status を ID または title で更新する |
| `elab.experiments.entry(experiment_id).download(...)` | 実験ノートを export する |
| `elab.experiments.entry(experiment_id).lock()` | 実験ノートを lock する |
| `elab.experiments.entry(experiment_id).unlock()` | 実験ノートを unlock する |
| `elab.experiments.entry(experiment_id).timestamp()` | 実験ノートに timestamp を付与する |
| `elab.experiments.entry(experiment_id).is_locked()` | lock されているか（items でも同じ） |
| `elab.experiments.entry(experiment_id).unlocked(relock=None)` | lock を外して編集し、抜けるときに戻す（with で使う） |
| `elab.experiments.entry(experiment_id).raw()` | API v2 の JSON のまま取得する |
| `elab.experiments.entry(experiment_id).patch(**fields)` | 属性（body・title など）をそのまま PATCH する |
| `elab.experiments.entry(experiment_id).fields` | extra_fields を `{項目名: 値}` として読み書きする |
| `elab.experiments.entry(experiment_id).id` | entry の ID（items でも同じ） |
| `elab.items.list(...)` | Resource / Database item 一覧を `DataFrame` で取得する |
| `elab.items.all(full=False, cache_dir=None, category_title=None)` | Resource / Database item を API の JSON（dict）のリストで取得する |
| `elab.items.latest_id(...)` | 最新の Resource / Database item ID を取得する |
| `elab.items.init(..., tags=...)` | Resource / Database item を作成し、必要に応じてタグも初期化する |
| `elab.items.find(title, ...)` | title 完全一致で Resource / Database item を検索する |
| `elab.items.entry(item_id).category()` | Resource / Database item の category ID と title を取得する |
| `elab.items.entry(item_id).category_id()` | Resource / Database item の category ID を取得する |
| `elab.items.entry(item_id).category_title()` | Resource / Database item の category title を取得する |
| `elab.items.entry(item_id).set_category(...)` | Resource / Database item の category を ID または title で更新する |
| `elab.items.entry(item_id).status()` | Resource / Database item の status ID と title を取得する |
| `elab.items.entry(item_id).status_id()` | Resource / Database item の status ID を取得する |
| `elab.items.entry(item_id).status_title()` | Resource / Database item の status title を取得する |
| `elab.items.entry(item_id).set_status(...)` | Resource / Database item の status を ID または title で更新する |
| `elab.items.entry(item_id).download(...)` | Resource / Database item を export する |
| `elab.items.entry(item_id).lock()` | Resource / Database item を lock する |
| `elab.items.entry(item_id).unlock()` | Resource / Database item を unlock する |
| `elab.items.entry(item_id).timestamp()` | Resource / Database item に timestamp を付与する |
| `elab.items.entry(item_id).unlocked(relock=None)` / `.raw()` / `.patch(**fields)` / `.fields` | Experiment と同じ |

## search / metadata / link / tags

| 呼び出し | 内容 |
| --- | --- |
| `elab.experiments.query.search(...)` | 条件を指定して実験ノートを検索する |
| `elab.experiments.query.first(...)` | 検索結果の最初の 1 件を取得する |
| `elab.experiments.query.ids(...)` | 検索結果の ID 一覧を取得する |
| `elab.items.query.search(...)` | 条件を指定して Resource / Database item を検索する |
| `elab.items.query.first(...)` | 検索結果の最初の 1 件を取得する |
| `elab.items.query.ids(...)` | 検索結果の ID 一覧を取得する |
| `elab.experiments.entry(experiment_id).metadata.get()` | 実験ノート metadata を取得する |
| `elab.experiments.entry(experiment_id).metadata.update(...)` | 実験ノート metadata を更新する |
| `elab.experiments.entry(experiment_id).metadata.structured()` | 実験ノート structured metadata を取得する |
| `elab.experiments.entry(experiment_id).metadata.update_structured(...)` | 実験ノート structured metadata を更新する |
| `elab.experiments.entry(experiment_id).metadata.delete_structured()` | 実験ノート structured metadata を削除する |
| `elab.items.entry(item_id).metadata.get()` | Resource / Database item metadata を取得する |
| `elab.items.entry(item_id).metadata.update(...)` | Resource / Database item metadata を更新する |
| `elab.items.entry(item_id).metadata.structured()` | Resource / Database item structured metadata を取得する |
| `elab.items.entry(item_id).metadata.update_structured(...)` | Resource / Database item structured metadata を更新する |
| `elab.items.entry(item_id).metadata.delete_structured()` | Resource / Database item structured metadata を削除する |
| `entry(id).set_item_field(field_name, item_title=, item_category_title=)` / `set_item_field_and_link(...)` | items 型の項目に Resource item を入れる（`_and_link` はリンクも作る。Experiment / item 共通） |
| `entry(id).set_experiment_field(field_name, experiment_title=, experiment_category_title=)` / `set_experiment_field_and_link(...)` | experiments 型の項目に Experiment を入れる（Experiment / item 共通） |
| `elab.experiments.entry(experiment_id).links` | Experiment を source とする link service を取得する |
| `elab.items.entry(item_id).links` | Resource item を source とする link service を取得する |
| `entry(id).links.add_item(target_item_id=)` / `.add_experiment(target_experiment_id=)` / `.item_list()` / `.experiment_list()` / `.unlink_item(...)` / `.unlink_experiment(...)` | リンクの作成・一覧・削除 |
| `elab.tags.load_allowed(csv_path)` | CSV から許可タグ一覧を読み込む |
| `elab.experiments.entry(experiment_id).tags.add(...)` | 実験ノートにタグを追加する |
| `elab.experiments.entry(experiment_id).tags.clear(...)` | 実験ノートのタグを削除する |
| `elab.items.entry(item_id).tags.add(...)` | Resource / Database item にタグを追加する |
| `elab.items.entry(item_id).tags.clear(...)` | Resource / Database item のタグを削除する |

## steps / permissions

| 呼び出し | 内容 |
| --- | --- |
| `elab.experiments.entry(experiment_id).steps.list()` | 実験ノートの Steps を取得する |
| `elab.experiments.entry(experiment_id).steps.add(body, ...)` | 実験ノートに Step を追加する |
| `elab.experiments.entry(experiment_id).steps.update(step_id, body=..., finished=...)` | Step 本文を更新する |
| `elab.experiments.entry(experiment_id).steps.set_finished(step_id, ...)` | Step のチェック状態を更新する |
| `elab.experiments.entry(experiment_id).steps.set_finished_by_body(...)` | 本文で検索して Step のチェック状態を更新する |
| `elab.items.entry(item_id).steps.list()` | Resource / Database item の Steps を取得する |
| `elab.items.entry(item_id).steps.add(body, ...)` | Resource / Database item に Step を追加する |
| `entry(id).steps.toggle(step_id)` / `.delete(step_id)` / `.replace(step_bodies)` / `.copy_to(target_entity_id)` / `.raw()` | Step の反転・削除・置き換え・コピー・raw 取得（Experiment / item 共通） |
| `elab.experiments.entry(experiment_id).permissions.read()` | 実験ノートの permissions を取得する |
| `elab.experiments.entry(experiment_id).permissions.base_permissions()` | 基本権限一覧を取得する |
| `elab.experiments.entry(experiment_id).permissions.usergroups(...)` | User Group 一覧を取得する |
| `elab.experiments.entry(experiment_id).permissions.users(...)` | user 一覧を取得する |
| `elab.experiments.entry(experiment_id).permissions.set_read_permissions(...)` | 実験ノートの閲覧権限を設定する |
| `elab.experiments.entry(experiment_id).permissions.set_write_permissions(...)` | 実験ノートの編集権限を設定する |
| `elab.experiments.entry(experiment_id).permissions.set_read_base(...)` | 実験ノートの閲覧基本権限だけを設定する |
| `elab.experiments.entry(experiment_id).permissions.set_write_base(...)` | 実験ノートの編集基本権限だけを設定する |
| `elab.items.entry(item_id).permissions.set_read_permissions(...)` | Resource / Database item の閲覧権限を設定する |
| `elab.items.entry(item_id).permissions.set_write_permissions(...)` | Resource / Database item の編集権限を設定する |

## HTML table / files / images

| 呼び出し | 内容 |
| --- | --- |
| `elab.experiments.entry(experiment_id).tables.list()` | 実験ノート本文中の HTML table 一覧を取得する |
| `elab.experiments.entry(experiment_id).tables.update_horizontal(...)` | 横型 HTML table を更新する |
| `elab.experiments.entry(experiment_id).tables.clear_horizontal(...)` | 横型 HTML table をヘッダー行と空の値行のみにリセットする |
| `elab.experiments.entry(experiment_id).tables.update_vertical(...)` | 縦型 HTML table を更新する |
| `elab.experiments.entry(experiment_id).tables.get_horizontal(...)` | 横型 HTML table の値を取得する |
| `elab.experiments.entry(experiment_id).tables.get_vertical(...)` | 縦型 HTML table の値を取得する |
| `elab.experiments.entry(experiment_id).tables.set_collapsible(...)` | HTML table を折りたたみ表示にする |
| `elab.items.entry(item_id).tables.list()` | Resource item 本文中の HTML table 一覧を取得する |
| `elab.items.entry(item_id).tables.update_horizontal(...)` | 横型 HTML table を更新する |
| `elab.items.entry(item_id).tables.clear_horizontal(...)` | 横型 HTML table をヘッダー行と空の値行のみにリセットする |
| `elab.items.entry(item_id).tables.update_vertical(...)` | 縦型 HTML table を更新する |
| `elab.items.entry(item_id).tables.get_horizontal(...)` | 横型 HTML table の値を取得する |
| `elab.items.entry(item_id).tables.get_vertical(...)` | 縦型 HTML table の値を取得する |
| `elab.items.entry(item_id).tables.set_collapsible(...)` | HTML table を折りたたみ表示にする |
| `elab.experiments.entry(experiment_id).files.list()` | 実験ノートの添付ファイル一覧を取得する |
| `elab.experiments.entry(experiment_id).files.upload(...)` | 実験ノートにファイルを upload する |
| `elab.experiments.entry(experiment_id).files.download(...)` | upload ID を指定して download する |
| `elab.experiments.entry(experiment_id).files.download_by_name(...)` | ファイル名を指定して download する |
| `elab.experiments.entry(experiment_id).files.download_all(...)` | 添付ファイルをすべて folder に download する |
| `elab.experiments.entry(experiment_id).files.download_all_zip(...)` | 添付ファイルをすべて zip にまとめて保存する |
| `elab.experiments.entry(experiment_id).files.delete(...)` | upload ID を指定して削除する |
| `elab.experiments.entry(experiment_id).files.delete_by_name(...)` | ファイル名を指定して削除する |
| `elab.experiments.entry(experiment_id).files.delete_all(confirm=True)` | 添付ファイルをすべて削除する |
| `elab.items.entry(item_id).files` | Resource item の file service を取得する |
| `elab.items.entry(item_id).files.download_all_zip(...)` | Resource item の添付ファイルをすべて zip にまとめて保存する |
| `elab.experiments.entry(experiment_id).images.append(...)` | 画像を upload して実験ノート本文に追加する |
| `elab.items.entry(item_id).images.append(...)` | 画像を upload して Resource item 本文に追加する |

## 確かめと計画（[15. 確かめと計画](15_確かめと計画.md)）

| 呼び出し | 内容 |
| --- | --- |
| `Schema.load(path)` / `Schema.from_dict(d)` | スキーマ（JSON・Excel。BENTEN の eln_schema.json の形も）を読む |
| `schema.validate(fields, category, *, resolve=None, partial=False)` | 項目を確かめて `ValidationResult`（`ok`・`errors`・`warnings`・`to_frame()`・`raise_for_errors()`） |
| `schema.validate_entry(entry_dict)` | API から読んだ entry を確かめる（カテゴリは entry から） |
| `schema.register_rule(name, func, check_empty=False)` / `@schema.rule(name)` | 独自の規則を足す（`func(value, arg, ctx)`） |
| `schema.register_enum("vocab:xxx", func)` | 外の列挙の中身を渡す |
| `elab.use_schema(schema, on_write=True)` | 書き込みの前に自動で確かめる（誤りは止める・注意は通す） |
| `entry.fields.validate(schema=None, category=None, resolve=True)` / `entry.validate(...)` | entry のいまの項目を確かめる |
| `entry.fields.update({...}, dry_run=, record=, validate=)` | 試行・変更の記録・スキーマつきの書き込み |
| `entry.patch(..., dry_run=, record=)` / `entry.tags.add(..., dry_run=, record=)` | 同上 |
| `entry.links.add_item(id, dry_run=, record=)` / `add_experiment(...)` | 同上 |
| `entry.files.upload(path, dry_run=, record=)` / `entry.lock(dry_run=, record=)` / `unlock(...)` | 同上 |
| `elab.items.init(..., dry_run=, record=, validate=)` / `elab.experiments.init(...)` | 同上（作成） |
| `elab.plan()` | 計画（`Plan`）を作る |
| `plan.update_fields` / `patch` / `add_tags` / `add_link` / `upload` / `lock` / `unlock` / `create` | 計画に操作を足す |
| `print(plan)` / `plan.to_frame()` / `plan.to_records()` / `plan.to_dict()` | 前の値 → 新しい値を見る |
| `plan.check(schema, full=False)` / `plan.backup(path)` / `plan.execute(backup_dir=, record=, schema=)` | 確かめる・控える・実行する（`plan.created_ids`） |
| `elab.items.find_existing(title=, category_title=, category_id=, fields=, cache_dir=, entries=)` | 項目の組み合わせで既にある entry を探す（experiments も同じ） |
| `elab.items.upsert(title=, fields=, category_title=, match=, on_exists=, on_many=, dry_run=, record=, validate=, ...)` | 無ければ作る・あれば更新する／止める（`UpsertResult`） |
| `elab.items.resolve_id(title=, category_title=, fields=)` | 条件に合う 1 件の ID（0 件・複数なら止める） |
| `entry.fields.set_link(name, target=None, *, title=, category_title=, fields=, also_link=False, dry_run=, record=)` | リンクの項目に ID を入れる（リンク先のカテゴリも確かめる） |
| `Ref(title=, category_title=, fields=, kind=, id=)` | 書き込む前に ID を探す値 |
| `ChangeRecord(by=, reason=, extra={})` | 変更の記録（`record=` に渡す。コメントに残る） |
| `entry.comments.list()` / `entry.comments.add(text)` | コメントを読む・足す |
| `elab.check_sdk()` | 入っている elabapi_python に無い API のクラス・メソッドの一覧 |
| 例外 | `SchemaError`（`.issues`）、`LinkResolutionError` / `NotFoundError` / `AmbiguousError`（`.candidates`）、`DuplicateError`（`.existing`） |
