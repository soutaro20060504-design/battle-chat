from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class Battle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    army1_name = db.Column(db.String(100), nullable=False)
    army2_name = db.Column(db.String(100), nullable=False)
    creator_session = db.Column(db.String(100))
    phase = db.Column(db.String(50), default='preparation')  # preparation, winter_prep, winter_battle, summer_prep, summer_battle, finished
    prep_end_time = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    armies = db.relationship('Army', backref='battle', lazy=True)
    users = db.relationship('User', backref='battle', lazy=True)
    messages = db.relationship('ChatMessage', backref='battle', lazy=True)
    castles = db.relationship('Castle', backref='battle', lazy=True)
    votes = db.relationship('Vote', backref='battle', lazy=True)

class Army(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    battle_id = db.Column(db.Integer, db.ForeignKey('battle.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    army_number = db.Column(db.Integer, nullable=False)  # 1 or 2
    points = db.Column(db.Integer, default=100)
    
    users = db.relationship('User', backref='army', lazy=True)
    castles = db.relationship('Castle', backref='army', lazy=True)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(100), nullable=False)
    nickname = db.Column(db.String(50), nullable=False)
    battle_id = db.Column(db.Integer, db.ForeignKey('battle.id'), nullable=False)
    army_id = db.Column(db.Integer, db.ForeignKey('army.id'), nullable=False)
    role = db.Column(db.String(50), default='soldier')  # soldier, general, vice_general, castle_general_1-5
    user_type = db.Column(db.String(50), default='soldier')  # soldier, spectator
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    messages = db.relationship('ChatMessage', backref='user', lazy=True)
    votes_cast = db.relationship('Vote', foreign_keys='Vote.voter_id', backref='voter', lazy=True)
    votes_received = db.relationship('Vote', foreign_keys='Vote.candidate_id', backref='candidate', lazy=True)

class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    battle_id = db.Column(db.Integer, db.ForeignKey('battle.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    room_type = db.Column(db.String(50), nullable=False)  # army, spectators, vice_generals, main_battlefield, castle
    room_id = db.Column(db.String(50))
    content = db.Column(db.Text, nullable=False)
    is_god = db.Column(db.Boolean, default=False)
    army_id = db.Column(db.Integer, db.ForeignKey('army.id'))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Castle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    battle_id = db.Column(db.Integer, db.ForeignKey('battle.id'), nullable=False)
    army_id = db.Column(db.Integer, db.ForeignKey('army.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    castle_number = db.Column(db.Integer, nullable=False)  # 1-5
    is_destroyed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Vote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    battle_id = db.Column(db.Integer, db.ForeignKey('battle.id'), nullable=False)
    voter_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    candidate_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    vote_type = db.Column(db.String(50), nullable=False)  # general, castle_vote, main_vote
    target_id = db.Column(db.Integer)  # castle_id for castle votes
    vote_value = db.Column(db.Integer)  # percentage for battlefield votes
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)