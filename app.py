from flask import Flask, render_template, request, session, redirect, url_for, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room
from datetime import datetime, timedelta
import secrets
import json
from models import db, Battle, User, ChatMessage, Castle, Vote, Army
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = secrets.token_hex(16)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///battle_chat.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# グローバル状態管理
battle_states = {}

@app.route('/')
def index():
    battles = Battle.query.filter_by(is_active=True).all()
    return render_template('index.html', battles=battles)

@app.route('/create_battle', methods=['GET', 'POST'])
def create_battle():
    if request.method == 'POST':
        title = request.form.get('title')
        army1_name = request.form.get('army1_name')
        army2_name = request.form.get('army2_name')
        
        battle = Battle(
            title=title,
            army1_name=army1_name,
            army2_name=army2_name,
            creator_session=session.get('user_id'),
            phase='preparation'
        )
        db.session.add(battle)
        db.session.flush()
        
        # 両軍を作成
        army1 = Army(battle_id=battle.id, name=army1_name, army_number=1, points=100)
        army2 = Army(battle_id=battle.id, name=army2_name, army_number=2, points=100)
        db.session.add(army1)
        db.session.add(army2)
        
        db.session.commit()
        
        session['god_of_battle'] = battle.id
        return redirect(url_for('battle_room', battle_id=battle.id))
    
    return render_template('create_battle.html')

@app.route('/battle/<int:battle_id>')
def battle_room(battle_id):
    battle = Battle.query.get_or_404(battle_id)
    user_id = session.get('user_id')
    
    user = None
    if user_id:
        user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    
    is_god = session.get('god_of_battle') == battle_id
    
    armies = Army.query.filter_by(battle_id=battle_id).all()
    castles = Castle.query.filter_by(battle_id=battle_id).all()
    
    return render_template('battle.html', 
                         battle=battle, 
                         user=user, 
                         is_god=is_god,
                         armies=armies,
                         castles=castles)

@app.route('/join_army/<int:battle_id>/<int:army_num>', methods=['POST'])
def join_army(battle_id, army_num):
    nickname = request.form.get('nickname')
    
    if not nickname:
        return jsonify({'error': 'ニックネームを入力してください'}), 400
    
    user_id = session.get('user_id')
    if not user_id:
        user_id = secrets.token_hex(16)
        session['user_id'] = user_id
    
    # 既に参加しているかチェック
    existing_user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    if existing_user:
        return jsonify({'error': '既に軍に参加しています'}), 400
    
    army = Army.query.filter_by(battle_id=battle_id, army_number=army_num).first()
    if not army:
        return jsonify({'error': '軍が見つかりません'}), 404
    
    user = User(
        session_id=user_id,
        nickname=nickname,
        battle_id=battle_id,
        army_id=army.id,
        user_type='soldier'
    )
    db.session.add(user)
    db.session.commit()
    
    return jsonify({'success': True, 'user_id': user.id})

@socketio.on('connect')
def handle_connect():
    user_id = session.get('user_id')
    emit('connected', {'user_id': user_id})

@socketio.on('join_battle')
def handle_join_battle(data):
    battle_id = data.get('battle_id')
    user_id = session.get('user_id')
    
    join_room(f'battle_{battle_id}')
    
    user = None
    if user_id:
        user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    
    is_god = session.get('god_of_battle') == battle_id
    
    if user:
        join_room(f'army_{user.army_id}')
        if user.role == 'vice_general':
            join_room(f'vice_generals_{battle_id}')
    elif is_god:
        # 神は全てのチャットルームに参加
        armies = Army.query.filter_by(battle_id=battle_id).all()
        for army in armies:
            join_room(f'army_{army.id}')
        join_room(f'vice_generals_{battle_id}')
    else:
        join_room(f'spectators_{battle_id}')
    
    emit('joined_battle', {'battle_id': battle_id}, room=request.sid)

@socketio.on('send_message')
def handle_message(data):
    battle_id = data.get('battle_id')
    room_type = data.get('room_type')
    room_id = data.get('room_id')
    content = data.get('content')
    
    if len(content) > 1000:
        emit('error', {'message': 'メッセージは1000文字以内です'}, room=request.sid)
        return
    
    user_id = session.get('user_id')
    user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    is_god = session.get('god_of_battle') == battle_id
    
    # 権限チェック
    can_post = False
    display_name = '神' if is_god else (user.nickname if user else '観戦者')
    
    if room_type == 'army':
        if user and user.army_id == int(room_id):
            can_post = True
    elif room_type == 'spectators':
        if not user and not is_god:
            can_post = True
    elif room_type == 'vice_generals':
        if user and (user.role == 'vice_general' or user.role in ['castle_general_1', 'castle_general_2', 'castle_general_3', 'castle_general_4', 'castle_general_5']):
            can_post = True
    elif room_type == 'main_battlefield':
        if user and user.role == 'general':
            can_post = True
            # レス数チェック
            battle = Battle.query.get(battle_id)
            if battle.phase in ['winter_battle', 'summer_battle']:
                army_messages = ChatMessage.query.filter_by(
                    battle_id=battle_id,
                    room_type='main_battlefield',
                    army_id=user.army_id
                ).count()
                if army_messages >= 30:
                    emit('error', {'message': '30レスに達しました'}, room=request.sid)
                    return
    elif room_type == 'castle':
        castle = Castle.query.get(int(room_id))
        if castle and user:
            if castle.army_id == user.army_id and user.role == f'castle_general_{castle.castle_number}':
                can_post = True
            elif castle.army_id != user.army_id:
                # 攻撃側も投稿可能
                can_post = True
                # レス数チェック
                castle_messages = ChatMessage.query.filter_by(
                    battle_id=battle_id,
                    room_type='castle',
                    room_id=room_id
                ).count()
                if castle_messages >= 20:
                    emit('error', {'message': '20レスに達しました'}, room=request.sid)
                    return
    
    if not can_post:
        emit('error', {'message': '投稿権限がありません'}, room=request.sid)
        return
    
    # メッセージ保存
    message = ChatMessage(
        battle_id=battle_id,
        user_id=user.id if user else None,
        room_type=room_type,
        room_id=room_id,
        content=content,
        is_god=is_god,
        army_id=user.army_id if user else None
    )
    db.session.add(message)
    db.session.commit()
    
    # ブロードキャスト
    room_name = f'{room_type}_{room_id}' if room_id else f'{room_type}_{battle_id}'
    
    emit('new_message', {
        'id': message.id,
        'sender': display_name,
        'content': content,
        'timestamp': message.timestamp.strftime('%H:%M:%S'),
        'is_god': is_god
    }, room=room_name)

@socketio.on('vote_general')
def handle_vote_general(data):
    battle_id = data.get('battle_id')
    candidate_id = data.get('candidate_id')
    
    user_id = session.get('user_id')
    user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    
    if not user:
        emit('error', {'message': '投票権限がありません'}, room=request.sid)
        return
    
    # 既に投票したかチェック
    existing_vote = Vote.query.filter_by(
        battle_id=battle_id,
        voter_id=user.id,
        vote_type='general'
    ).first()
    
    if existing_vote:
        emit('error', {'message': '既に投票済みです'}, room=request.sid)
        return
    
    vote = Vote(
        battle_id=battle_id,
        voter_id=user.id,
        candidate_id=candidate_id,
        vote_type='general'
    )
    db.session.add(vote)
    db.session.commit()
    
    emit('vote_recorded', {'success': True}, room=request.sid)

@socketio.on('create_castle')
def handle_create_castle(data):
    battle_id = data.get('battle_id')
    castle_name = data.get('castle_name')
    castle_number = data.get('castle_number')
    
    user_id = session.get('user_id')
    user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    
    if not user or user.role != 'general':
        emit('error', {'message': '総大将のみが城を作成できます'}, room=request.sid)
        return
    
    # 城の数チェック
    castle_count = Castle.query.filter_by(battle_id=battle_id, army_id=user.army_id).count()
    if castle_count >= 5:
        emit('error', {'message': '城は5つまでです'}, room=request.sid)
        return
    
    castle = Castle(
        battle_id=battle_id,
        army_id=user.army_id,
        name=castle_name,
        castle_number=castle_number
    )
    db.session.add(castle)
    db.session.commit()
    
    emit('castle_created', {
        'id': castle.id,
        'name': castle_name,
        'castle_number': castle_number
    }, room=f'battle_{battle_id}')

@socketio.on('start_phase')
def handle_start_phase(data):
    battle_id = data.get('battle_id')
    phase = data.get('phase')
    
    is_god = session.get('god_of_battle') == battle_id
    if not is_god:
        emit('error', {'message': '神のみがフェーズを開始できます'}, room=request.sid)
        return
    
    battle = Battle.query.get(battle_id)
    battle.phase = phase
    
    if phase in ['winter_prep', 'summer_prep']:
        battle.prep_end_time = datetime.utcnow() + timedelta(minutes=20)
    
    db.session.commit()
    
    emit('phase_changed', {
        'phase': phase,
        'prep_end_time': battle.prep_end_time.isoformat() if battle.prep_end_time else None
    }, room=f'battle_{battle_id}')

@app.route('/download_chat/<int:battle_id>')
def download_chat(battle_id):
    messages = ChatMessage.query.filter_by(battle_id=battle_id).order_by(ChatMessage.timestamp).all()
    
    chat_log = []
    for msg in messages:
        sender = '神' if msg.is_god else (msg.user.nickname if msg.user else '観戦者')
        chat_log.append(f"[{msg.timestamp.strftime('%Y-%m-%d %H:%M:%S')}] {sender}: {msg.content}")
    
    return '\n'.join(chat_log), 200, {
        'Content-Type': 'text/plain; charset=utf-8',
        'Content-Disposition': f'attachment; filename=chat_log_{battle_id}.txt'
    }

@app.route('/api/castle/<int:castle_id>')
def get_castle(castle_id):
    castle = Castle.query.get_or_404(castle_id)
    return jsonify({
        'id': castle.id,
        'name': castle.name,
        'army_name': castle.army.name,
        'is_destroyed': castle.is_destroyed
    })

@app.route('/api/battle/<int:battle_id>/stats')
def get_battle_stats(battle_id):
    battle = Battle.query.get_or_404(battle_id)
    armies = Army.query.filter_by(battle_id=battle_id).all()
    
    stats = {
        'phase': battle.phase,
        'armies': []
    }
    
    for army in armies:
        stats['armies'].append({
            'id': army.id,
            'name': army.name,
            'points': army.points,
            'user_count': len(army.users),
            'castle_count': len([c for c in army.castles if not c.is_destroyed])
        })
    
    return jsonify(stats)

@socketio.on('assign_role')
def handle_assign_role(data):
    battle_id = data.get('battle_id')
    user_id = data.get('user_id')
    role = data.get('role')
    
    assigner_session = session.get('user_id')
    assigner = User.query.filter_by(session_id=assigner_session, battle_id=battle_id).first()
    
    # 権限チェック
    can_assign = False
    if role == 'vice_general' and assigner and assigner.role == 'general':
        can_assign = True
    elif role.startswith('castle_general_') and assigner and assigner.role == 'vice_general':
        can_assign = True
    
    if not can_assign:
        emit('error', {'message': '役職指名の権限がありません'}, room=request.sid)
        return
    
    target_user = User.query.get(user_id)
    if not target_user or target_user.battle_id != battle_id:
        emit('error', {'message': 'ユーザーが見つかりません'}, room=request.sid)
        return
    
    target_user.role = role
    db.session.commit()
    
    emit('role_assigned', {
        'user_id': user_id,
        'user_name': target_user.nickname,
        'role': role
    }, room=f'battle_{battle_id}')

@socketio.on('end_battle')
def handle_end_battle(data):
    battle_id = data.get('battle_id')
    
    is_god = session.get('god_of_battle') == battle_id
    if not is_god:
        emit('error', {'message': '神のみが合戦を終了できます'}, room=request.sid)
        return
    
    battle = Battle.query.get(battle_id)
    battle.is_active = False
    battle.phase = 'finished'
    db.session.commit()
    
    # 勝敗判定
    armies = Army.query.filter_by(battle_id=battle_id).order_by(Army.points.desc()).all()
    winner = armies[0] if len(armies) > 0 else None
    
    emit('battle_ended', {
        'winner': winner.name if winner else None,
        'winner_points': winner.points if winner else 0
    }, room=f'battle_{battle_id}')

@socketio.on('start_vote')
def handle_start_vote(data):
    battle_id = data.get('battle_id')
    vote_type = data.get('vote_type')  # 'castle' or 'main'
    target_id = data.get('target_id')  # castle_id if castle vote
    
    is_god = session.get('god_of_battle') == battle_id
    if not is_god:
        # 両軍の同意チェック（簡易実装）
        pass
    
    emit('vote_started', {
        'vote_type': vote_type,
        'target_id': target_id
    }, room=f'battle_{battle_id}')

@socketio.on('cast_vote')
def handle_cast_vote(data):
    battle_id = data.get('battle_id')
    vote_type = data.get('vote_type')
    target_id = data.get('target_id')
    vote_for_army = data.get('vote_for_army')  # 1 or 2
    
    user_id = session.get('user_id')
    user = User.query.filter_by(session_id=user_id, battle_id=battle_id).first()
    
    # 観戦者のみ投票可能
    if user:
        emit('error', {'message': '軍所属者は投票できません'}, room=request.sid)
        return
    
    # 投票記録（簡易実装 - 実際はより厳密な管理が必要）
    vote = Vote(
        battle_id=battle_id,
        voter_id=None,  # 観戦者なのでNone
        vote_type=vote_type,
        target_id=target_id,
        vote_value=vote_for_army
    )
    db.session.add(vote)
    db.session.commit()
    
    emit('vote_cast', {'success': True}, room=request.sid)

@socketio.on('finalize_vote')
def handle_finalize_vote(data):
    battle_id = data.get('battle_id')
    vote_type = data.get('vote_type')
    target_id = data.get('target_id')
    
    is_god = session.get('god_of_battle') == battle_id
    if not is_god:
        emit('error', {'message': '神のみが投票を確定できます'}, room=request.sid)
        return
    
    # 投票集計
    votes = Vote.query.filter_by(
        battle_id=battle_id,
        vote_type=vote_type,
        target_id=target_id
    ).all()
    
    if not votes:
        emit('error', {'message': '投票がありません'}, room=request.sid)
        return
    
    # 集計
    army1_votes = sum(1 for v in votes if v.vote_value == 1)
    army2_votes = sum(1 for v in votes if v.vote_value == 2)
    total_votes = army1_votes + army2_votes
    
    if total_votes == 0:
        emit('error', {'message': '有効な投票がありません'}, room=request.sid)
        return
    
    army1_percentage = (army1_votes / total_votes) * 100
    army2_percentage = (army2_votes / total_votes) * 100
    
    # 勝敗判定とポイント更新
    if vote_type == 'castle':
        castle = Castle.query.get(target_id)
        if not castle:
            emit('error', {'message': '城が見つかりません'}, room=request.sid)
            return
        
        defending_army = castle.army
        attacking_percentage = army2_percentage if defending_army.army_number == 1 else army1_percentage
        
        if attacking_percentage >= 60:
            # 攻撃側勝利 - 城陥落
            castle.is_destroyed = True
            defending_army.points -= 10
            emit('castle_destroyed', {
                'castle_id': castle.id,
                'castle_name': castle.name
            }, room=f'battle_{battle_id}')
        elif attacking_percentage <= 40:
            # 守備側勝利 - 攻撃失敗
            attacking_army = Army.query.filter_by(
                battle_id=battle_id,
                army_number=1 if defending_army.army_number == 2 else 2
            ).first()
            attacking_army.points -= 5
    
    elif vote_type == 'main':
        # 本戦場の投票
        army1 = Army.query.filter_by(battle_id=battle_id, army_number=1).first()
        army2 = Army.query.filter_by(battle_id=battle_id, army_number=2).first()
        
        army1.points -= int(army2_percentage)
        army2.points -= int(army1_percentage)
    
    db.session.commit()
    
    # 結果をブロードキャスト
    emit('vote_result', {
        'vote_type': vote_type,
        'target_id': target_id,
        'army1_percentage': army1_percentage,
        'army2_percentage': army2_percentage
    }, room=f'battle_{battle_id}')
    
    # ポイント更新を送信
    armies = Army.query.filter_by(battle_id=battle_id).all()
    for army in armies:
        emit('points_updated', {
            'army_id': army.id,
            'points': army.points
        }, room=f'battle_{battle_id}')

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)