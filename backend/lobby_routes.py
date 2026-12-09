"""FastAPI party lobby & invite router."""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import PartyInvite, PartyLobby, PartyMember, PlayerStats, QueueEntry, User

router = APIRouter(prefix="/lobby", tags=["lobby"])

INVITE_TTL_SECONDS = 300  # 5 minutes

PARTY_MAX_PLAYERS = {
    "1v1": 1,
    "2v2": 2,
    "5v5": 5,
}

PARTY_MODE_ALIASES = {
    "1v1": "1v1",
    "1x1": "1v1",
    "1х1": "1v1",
    "2v2": "2v2",
    "2x2": "2v2",
    "2х2": "2v2",
    "wingman": "2v2",
    "5v5": "5v5",
    "5x5": "5v5",
    "5х5": "5v5",
}

PARTY_MODE_LABELS = {
    "1v1": "1х1",
    "2v2": "2х2",
    "5v5": "5х5",
}


def normalize_party_mode(mode: str) -> str:
    value = (mode or "1v1").strip().lower()
    normalized = PARTY_MODE_ALIASES.get(value)
    if not normalized:
        raise HTTPException(400, f"Неподдерживаемый режим игры: {mode}")
    return normalized


def _plural_players(n: int) -> str:
    mod10 = n % 10
    mod100 = n % 100
    if mod10 == 1 and mod100 != 11:
        return "игрок"
    if 2 <= mod10 <= 4 and not (12 <= mod100 <= 14):
        return "игрока"
    return "игроков"


def _ensure_stats(user: User, db: Session) -> PlayerStats:
    if not user.stats:
        stats = PlayerStats(user_id=user.id)
        db.add(stats)
        db.flush()
        db.refresh(user)
        return stats
    return user.stats


def expire_stale_invites(db: Session) -> None:
    now = datetime.utcnow()
    stale = (
        db.query(PartyInvite)
        .filter(PartyInvite.status == "pending", PartyInvite.expires_at <= now)
        .all()
    )
    if stale:
        for inv in stale:
            inv.status = "expired"
            inv.responded_at = now
        db.commit()


def _serialize_member(member: PartyMember, leader_id: int, db: Session) -> dict:
    user = member.user
    stats = _ensure_stats(user, db)
    return {
        "user_id": user.id,
        "username": user.username or f"Player_{user.id}",
        "elo": stats.elo if stats else 1000,
        "matches_played": stats.matches_played if stats else 0,
        "wins": stats.wins if stats else 0,
        "losses": stats.losses if stats else 0,
        "country": user.country,
        "avatar_url": user.avatar_url,
        "current_room_id": user.current_room_id,
        "slot_index": member.slot_index,
        "is_leader": user.id == leader_id,
    }


def _serialize_invite(invite: PartyInvite, db: Session) -> dict:
    now = datetime.utcnow()
    inviter = invite.inviter
    invitee = invite.invitee
    lobby = invite.lobby
    inviter_stats = _ensure_stats(inviter, db) if inviter else None
    invitee_stats = _ensure_stats(invitee, db) if invitee else None
    seconds_left = max(0, int((invite.expires_at - now).total_seconds())) if invite.expires_at else 0
    mode = lobby.game_mode if lobby else "2v2"
    return {
        "id": invite.id,
        "lobby_id": invite.lobby_id,
        "inviter_id": invite.inviter_id,
        "inviter_username": (inviter.username or f"Player_{inviter.id}") if inviter else "Игрок",
        "inviter_elo": inviter_stats.elo if inviter_stats else 1000,
        "invitee_id": invite.invitee_id,
        "invitee_username": (invitee.username or f"Player_{invitee.id}") if invitee else "Игрок",
        "invitee_elo": invitee_stats.elo if invitee_stats else 1000,
        "invitee_country": invitee.country if invitee else None,
        "slot_index": invite.slot_index,
        "game_mode": mode,
        "member_count": len(lobby.members) if lobby else 0,
        "max_players": PARTY_MAX_PLAYERS.get(mode, 5),
        "status": invite.status,
        "created_at": invite.created_at.isoformat() if invite.created_at else None,
        "expires_at": invite.expires_at.isoformat() if invite.expires_at else None,
        "seconds_left": seconds_left,
    }


def serialize_lobby(lobby: Optional[PartyLobby], db: Session) -> Optional[dict]:
    if not lobby:
        return None
    pending_invites = [inv for inv in lobby.invites if inv.status == "pending"]
    return {
        "id": lobby.id,
        "leader_id": lobby.leader_id,
        "game_mode": lobby.game_mode,
        "max_players": PARTY_MAX_PLAYERS.get(lobby.game_mode, 5),
        "members": [_serialize_member(m, lobby.leader_id, db) for m in lobby.members],
        "pending_invites": [_serialize_invite(inv, db) for inv in pending_invites],
    }


def _lobby_has_queued_member(lobby: PartyLobby, db: Session) -> bool:
    member_ids = [m.user_id for m in lobby.members]
    if not member_ids:
        return False
    return (
        db.query(QueueEntry)
        .filter(QueueEntry.user_id.in_(member_ids))
        .first()
        is not None
    )


def _remove_user_from_lobby(user_id: int, db: Session) -> Optional[PartyLobby]:
    membership = db.query(PartyMember).filter(PartyMember.user_id == user_id).first()
    if not membership:
        return None

    lobby = membership.lobby
    was_leader = lobby.leader_id == user_id
    db.delete(membership)
    db.flush()
    db.refresh(lobby)

    if not lobby.members:
        now = datetime.utcnow()
        for inv in lobby.invites:
            if inv.status == "pending":
                inv.status = "cancelled"
                inv.responded_at = now
        db.delete(lobby)
        db.flush()
        return None

    if was_leader:
        lobby.leader_id = lobby.members[0].user_id
        lobby.members[0].slot_index = None
    lobby.updated_at = datetime.utcnow()
    db.flush()
    return lobby


def _find_user_by_target(target: str, db: Session) -> Optional[User]:
    cleaned = (target or "").strip()
    if not cleaned:
        return None
    if cleaned.isdigit():
        by_id = db.query(User).filter(User.id == int(cleaned)).first()
        if by_id:
            return by_id
    return (
        db.query(User)
        .filter(func.lower(User.username) == cleaned.lower())
        .first()
    )


class LobbyModeRequest(BaseModel):
    user_id: int
    game_mode: str


class LobbyInviteRequest(BaseModel):
    inviter_id: int
    target: str
    game_mode: Optional[str] = None
    slot_index: Optional[int] = None


class LobbyInviteRespondRequest(BaseModel):
    user_id: int
    accept: bool = True


class LobbyCancelInviteRequest(BaseModel):
    user_id: int


class LobbyLeaveRequest(BaseModel):
    user_id: int


class LobbyKickRequest(BaseModel):
    leader_id: int
    target_user_id: int


@router.get("/current")
def get_current_lobby(user_id: int, db: Session = Depends(get_db)):
    expire_stale_invites(db)

    membership = db.query(PartyMember).filter(PartyMember.user_id == user_id).first()
    lobby = membership.lobby if membership else None

    incoming = (
        db.query(PartyInvite)
        .filter(PartyInvite.invitee_id == user_id, PartyInvite.status == "pending")
        .order_by(PartyInvite.created_at.desc())
        .all()
    )

    return {
        "lobby": serialize_lobby(lobby, db),
        "incoming_invites": [_serialize_invite(inv, db) for inv in incoming],
    }


@router.post("/mode")
def update_lobby_mode(payload: LobbyModeRequest, db: Session = Depends(get_db)):
    expire_stale_invites(db)
    mode = normalize_party_mode(payload.game_mode)

    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(404, "Пользователь не найден")

    membership = db.query(PartyMember).filter(PartyMember.user_id == payload.user_id).first()
    if not membership:
        lobby = PartyLobby(leader_id=user.id, game_mode=mode)
        db.add(lobby)
        db.flush()
        db.add(PartyMember(lobby_id=lobby.id, user_id=user.id, slot_index=None))
        db.commit()
        db.refresh(lobby)
        return {"lobby": serialize_lobby(lobby, db)}

    lobby = membership.lobby
    if lobby.leader_id != payload.user_id:
        raise HTTPException(403, "Только капитан лобби может менять режим игры")

    if _lobby_has_queued_member(lobby, db):
        raise HTTPException(400, "Нельзя сменить режим во время поиска матча")

    max_players = PARTY_MAX_PLAYERS[mode]
    current_count = len(lobby.members)
    if current_count > max_players:
        mode_label = PARTY_MODE_LABELS[mode]
        raise HTTPException(
            400,
            f"Нельзя переключиться на режим {mode_label}: в лобби сейчас {current_count} {_plural_players(current_count)} "
            f"(максимум {max_players}). Сначала исключите лишних игроков.",
        )

    lobby.game_mode = mode
    lobby.updated_at = datetime.utcnow()

    # Cancel excess pending invites that can no longer fit in the new mode
    free_slots = max(0, max_players - current_count)
    pending_invites = sorted(
        [inv for inv in lobby.invites if inv.status == "pending"],
        key=lambda inv: inv.created_at or datetime.min,
    )
    now = datetime.utcnow()
    for inv in pending_invites[free_slots:]:
        inv.status = "cancelled"
        inv.responded_at = now

    # Remap teammate slot_index for 2v2 so teammate always lands in slot 3
    if mode == "2v2":
        for member in lobby.members:
            if member.user_id != lobby.leader_id:
                member.slot_index = 3
        for inv in pending_invites[:free_slots]:
            inv.slot_index = 3

    db.commit()
    db.refresh(lobby)
    return {"lobby": serialize_lobby(lobby, db)}


@router.post("/invite")
def invite_player(payload: LobbyInviteRequest, db: Session = Depends(get_db)):
    expire_stale_invites(db)

    inviter = db.query(User).filter(User.id == payload.inviter_id).first()
    if not inviter:
        raise HTTPException(404, "Пользователь не найден")

    if inviter.current_room_id is not None:
        raise HTTPException(400, "Вы находитесь в активной комнате")

    invitee = _find_user_by_target(payload.target, db)
    if not invitee:
        raise HTTPException(404, "Аккаунт игрока не найден")

    if invitee.id == inviter.id:
        raise HTTPException(400, "Нельзя пригласить самого себя")

    if invitee.current_room_id is not None:
        raise HTTPException(400, "Этот игрок сейчас находится в другом матче")

    if db.query(QueueEntry).filter(QueueEntry.user_id == inviter.id).first():
        raise HTTPException(400, "Нельзя приглашать игроков во время поиска матча")

    if db.query(QueueEntry).filter(QueueEntry.user_id == invitee.id).first():
        raise HTTPException(400, "Этот игрок сейчас находится в поиске матча")

    requested_mode = normalize_party_mode(payload.game_mode) if payload.game_mode else None

    membership = db.query(PartyMember).filter(PartyMember.user_id == inviter.id).first()
    if membership:
        lobby = membership.lobby
        if lobby.leader_id != inviter.id:
            raise HTTPException(403, "Только капитан может приглашать игроков в лобби")
        if _lobby_has_queued_member(lobby, db):
            raise HTTPException(400, "Нельзя приглашать игроков во время поиска матча")
        if requested_mode and requested_mode != lobby.game_mode:
            if len(lobby.members) <= PARTY_MAX_PLAYERS[requested_mode]:
                lobby.game_mode = requested_mode
    else:
        mode = requested_mode or "2v2"
        if PARTY_MAX_PLAYERS[mode] <= 1:
            raise HTTPException(400, "В режиме 1х1 нельзя приглашать напарников")
        lobby = PartyLobby(leader_id=inviter.id, game_mode=mode)
        db.add(lobby)
        db.flush()
        db.add(PartyMember(lobby_id=lobby.id, user_id=inviter.id, slot_index=None))
        db.flush()
        db.refresh(lobby)

    max_players = PARTY_MAX_PLAYERS.get(lobby.game_mode, 5)
    if max_players <= 1:
        raise HTTPException(400, "В режиме 1х1 нельзя приглашать напарников")

    if any(m.user_id == invitee.id for m in lobby.members):
        raise HTTPException(400, "Этот игрок уже находится в лобби")

    if len(lobby.members) >= max_players:
        raise HTTPException(400, "Лобби уже заполнено для текущего режима")

    existing_invite = (
        db.query(PartyInvite)
        .filter(
            PartyInvite.lobby_id == lobby.id,
            PartyInvite.invitee_id == invitee.id,
            PartyInvite.status == "pending",
        )
        .first()
    )
    if existing_invite:
        raise HTTPException(400, "Приглашение этому игроку уже отправлено")

    now = datetime.utcnow()
    # If another pending invite already sits in this exact slot, replace it cleanly
    if payload.slot_index is not None:
        slot_conflicts = (
            db.query(PartyInvite)
            .filter(
                PartyInvite.lobby_id == lobby.id,
                PartyInvite.slot_index == payload.slot_index,
                PartyInvite.status == "pending",
            )
            .all()
        )
        for conflict in slot_conflicts:
            conflict.status = "cancelled"
            conflict.responded_at = now

    invite = PartyInvite(
        lobby_id=lobby.id,
        inviter_id=inviter.id,
        invitee_id=invitee.id,
        slot_index=payload.slot_index,
        status="pending",
        created_at=now,
        expires_at=now + timedelta(seconds=INVITE_TTL_SECONDS),
    )
    db.add(invite)
    lobby.updated_at = now
    db.commit()
    db.refresh(invite)
    db.refresh(lobby)

    return {
        "invite": _serialize_invite(invite, db),
        "lobby": serialize_lobby(lobby, db),
    }


@router.post("/invites/{invite_id}/respond")
def respond_to_invite(
    invite_id: int,
    payload: LobbyInviteRespondRequest,
    db: Session = Depends(get_db),
):
    expire_stale_invites(db)

    invite = db.query(PartyInvite).filter(PartyInvite.id == invite_id).first()
    if not invite:
        raise HTTPException(404, "Приглашение не найдено")

    if invite.invitee_id != payload.user_id:
        raise HTTPException(403, "Это приглашение предназначено другому игроку")

    if invite.status != "pending":
        raise HTTPException(400, "Приглашение уже недействительно или истекло")

    now = datetime.utcnow()
    if not payload.accept:
        invite.status = "declined"
        invite.responded_at = now
        db.commit()
        return {"status": "declined", "lobby": None}

    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(404, "Пользователь не найден")

    if user.current_room_id is not None:
        raise HTTPException(400, "Вы сейчас находитесь в активном матче")

    if db.query(QueueEntry).filter(QueueEntry.user_id == user.id).first():
        raise HTTPException(400, "Сначала отмените текущий поиск матча")

    lobby = invite.lobby
    if not lobby:
        invite.status = "expired"
        invite.responded_at = now
        db.commit()
        raise HTTPException(400, "Лобби больше не существует")

    if _lobby_has_queued_member(lobby, db):
        raise HTTPException(400, "Лобби уже находится в поиске матча")

    max_players = PARTY_MAX_PLAYERS.get(lobby.game_mode, 5)
    already_member = any(m.user_id == user.id for m in lobby.members)
    if not already_member and len(lobby.members) >= max_players:
        invite.status = "expired"
        invite.responded_at = now
        db.commit()
        raise HTTPException(400, "В лобби больше нет свободных мест")

    if not already_member:
        # Leave any previous lobby first
        existing_membership = db.query(PartyMember).filter(PartyMember.user_id == user.id).first()
        if existing_membership and existing_membership.lobby_id != lobby.id:
            _remove_user_from_lobby(user.id, db)

        # Ensure slot_index isn't already taken by another member
        taken_slots = {m.slot_index for m in lobby.members if m.slot_index is not None}
        assigned_slot = invite.slot_index if invite.slot_index not in taken_slots else None

        db.add(PartyMember(lobby_id=lobby.id, user_id=user.id, slot_index=assigned_slot))

    invite.status = "accepted"
    invite.responded_at = now
    lobby.updated_at = now

    # Cancel any other pending invites for this user to the same lobby
    duplicate_invites = (
        db.query(PartyInvite)
        .filter(
            PartyInvite.lobby_id == lobby.id,
            PartyInvite.invitee_id == user.id,
            PartyInvite.status == "pending",
            PartyInvite.id != invite.id,
        )
        .all()
    )
    for dup in duplicate_invites:
        dup.status = "cancelled"
        dup.responded_at = now

    db.commit()
    db.refresh(lobby)
    return {"status": "accepted", "lobby": serialize_lobby(lobby, db)}


@router.post("/invites/{invite_id}/cancel")
def cancel_invite(
    invite_id: int,
    payload: LobbyCancelInviteRequest,
    db: Session = Depends(get_db),
):
    expire_stale_invites(db)

    invite = db.query(PartyInvite).filter(PartyInvite.id == invite_id).first()
    if not invite:
        raise HTTPException(404, "Приглашение не найдено")

    lobby = invite.lobby
    if not lobby or lobby.leader_id != payload.user_id:
        raise HTTPException(403, "Только капитан может отменить приглашение")

    if invite.status == "pending":
        invite.status = "cancelled"
        invite.responded_at = datetime.utcnow()
        lobby.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(lobby)

    return {"lobby": serialize_lobby(lobby, db)}


@router.post("/leave")
def leave_lobby(payload: LobbyLeaveRequest, db: Session = Depends(get_db)):
    expire_stale_invites(db)
    _remove_user_from_lobby(payload.user_id, db)
    db.commit()
    return {"left": True, "lobby": None}


@router.post("/kick")
def kick_member(payload: LobbyKickRequest, db: Session = Depends(get_db)):
    expire_stale_invites(db)

    leader_membership = (
        db.query(PartyMember).filter(PartyMember.user_id == payload.leader_id).first()
    )
    if not leader_membership:
        raise HTTPException(404, "Лобби не найдено")

    lobby = leader_membership.lobby
    if lobby.leader_id != payload.leader_id:
        raise HTTPException(403, "Только капитан может исключать игроков из лобби")

    if payload.target_user_id == payload.leader_id:
        raise HTTPException(400, "Капитан не может исключить сам себя")

    if _lobby_has_queued_member(lobby, db):
        raise HTTPException(400, "Нельзя исключать игроков во время поиска матча")

    target_membership = (
        db.query(PartyMember)
        .filter(
            PartyMember.lobby_id == lobby.id,
            PartyMember.user_id == payload.target_user_id,
        )
        .first()
    )
    if not target_membership:
        raise HTTPException(404, "Игрок не найден в лобби")

    db.delete(target_membership)
    lobby.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(lobby)
    return {"lobby": serialize_lobby(lobby, db)}
