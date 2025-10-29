# セットアップ詳細手順

## ファイル配置

以下のようにファイルを配置してください：

```
battle-chat/
│
├── app.py
├── models.py
├── requirements.txt
├── Procfile
├── runtime.txt
├── .gitignore
├── README.md
│
└── templates/
    ├── base.html
    ├── index.html
    ├── create_battle.html
    └── battle.html
```

## ステップバイステップ

### 1. フォルダ作成

```bash
mkdir battle-chat
cd battle-chat
mkdir templates
```

### 2. ファイル作成

各ファイルを上記の構造通りに作成・配置してください。

**重要**: `battle.html` は2つのartifactに分かれていますが、実際は1つのファイルにまとめてください。

```html
<!-- templates/battle.html の内容 -->
{% extends "base.html" %}
<!-- battle_template (1/2) の内容をここに -->
<!-- battle_template_2 (2/2) の内容を続けて -->
```

### 3. 仮想環境セットアップ

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Mac/Linux
python3 -m venv venv
source venv/bin/activate
```

### 4. パッケージインストール

```bash
pip install -r requirements.txt
```

### 5. 初回起動

```bash
python app.py
```

初回起動時、自動的に `battle_chat.db` が作成されます。

### 6. ブラウザで確認

`http://localhost:5000` にアクセスしてください。

## よくある問題と解決方法

### 問題1: ModuleNotFoundError

**エラー**: `ModuleNotFoundError: No module named 'flask'`

**解決**:
```bash
pip install -r requirements.txt
```

### 問題2: templates not found

**エラー**: `jinja2.exceptions.TemplateNotFound: index.html`

**解決**:
- `templates` フォルダが `app.py` と同じディレクトリにあるか確認
- フォルダ名が `templates`（複数形）であることを確認

### 問題3: ポートが使用中

**エラー**: `Address already in use`

**解決**:
```python
# app.py の最後を変更
socketio.run(app, debug=True, host='0.0.0.0', port=8000)
```

### 問題4: データベースが壊れた

**解決**:
```bash
rm battle_chat.db
python app.py
```

## デプロイ前チェックリスト

- [ ] すべてのファイルが正しく配置されている
- [ ] ローカルで正常に動作する
- [ ] requirements.txt が最新
- [ ] .gitignore が設定されている
- [ ] SECRET_KEY が本番環境で変更されている（app.py）

## 本番環境での設定変更

### app.py の SECRET_KEY を変更

```python
# 本番環境では環境変数を使用
import os
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(16))
```

### データベースをPostgreSQLに変更（オプション）

```python
# 環境変数からDATABASE_URLを取得
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///battle_chat.db')

# PostgreSQLの場合、postgres://をpostgresql://に変換
if app.config['SQLALCHEMY_DATABASE_URI'].startswith('postgres://'):
    app.config['SQLALCHEMY_DATABASE_URI'] = app.config['SQLALCHEMY_DATABASE_URI'].replace('postgres://', 'postgresql://', 1)
```

requirements.txtに追加：
```
psycopg2-binary==2.9.9
```

## Render.comへのデプロイ手順

1. GitHubにリポジトリを作成
2. コードをプッシュ
3. Render.comで新しいWeb Serviceを作成
4. リポジトリを接続
5. 以下を設定：
   - **Name**: battle-chat（または任意の名前）
   - **Environment**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn --worker-class eventlet -w 1 app:app`
   - **Instance Type**: Free
6. 「Create Web Service」をクリック
7. デプロイ完了を待つ（5-10分）
8. 提供されたURLにアクセス

## Herokuへのデプロイ手順

```bash
# Heroku CLIでログイン
heroku login

# アプリケーション作成
heroku create battle-chat-unique-name

# Gitにコミット
git init
git add .
git commit -m "Initial commit"

# Herokuにプッシュ
git push heroku main

# アプリを開く
heroku open
```

## テスト手順

### 基本機能テスト

1. **合戦作成**
   - トップページで「合戦を作成する」
   - 命題を入力（例：「カレーにじゃがいも可否合戦」）
   - 軍名を入力（例：「じゃがいも賛成軍」「じゃがいも反対軍」）

2. **軍参加**
   - 別のブラウザ/シークレットウィンドウを開く
   - ニックネームを入力して第一軍に参加
   - さらに別のウィンドウで第二軍に参加

3. **チャット機能**
   - 軍チャットでメッセージを送信
   - 観戦者チャットを確認

4. **役職システム**
   - 総大将投票を実施
   - 副大将を指名
   - 城大将を指名

5. **城システム**
   - 総大将で城を建設
   - 城チャットでメッセージ送信

6. **フェーズ進行**
   - 神アカウントでフェーズを変更
   - 各フェーズで機能を確認

## パフォーマンス最適化

### データベースインデックス

```python
# models.py に追加
class ChatMessage(db.Model):
    # ... existing columns ...
    
    __table_args__ = (
        db.Index('idx_battle_room', 'battle_id', 'room_type'),
        db.Index('idx_timestamp', 'timestamp'),
    )
```

### メッセージ取得の最適化

```python
# 古いメッセージは取得しない
@socketio.on('load_messages')
def handle_load_messages(data):
    # 最新100件のみ取得
    messages = ChatMessage.query.filter_by(
        battle_id=data['battle_id'],
        room_type=data['room_type']
    ).order_by(ChatMessage.timestamp.desc()).limit(100).all()
```

## セキュリティ対策

1. **XSS対策**: テンプレートでの自動エスケープ（Jinja2デフォルト）
2. **CSRF対策**: Flask-WTFの導入（将来）
3. **SQL Injection**: SQLAlchemy ORMの使用
4. **レート制限**: Flask-Limiterの導入（将来）

```python
# 将来の実装例
from flask_limiter import Limiter

limiter = Limiter(
    app,
    key_func=lambda: session.get('user_id'),
    default_limits=["200 per day", "50 per hour"]
)
```

---

問題が発生した場合は、エラーメッセージを確認し、上記の解決方法を試してください。