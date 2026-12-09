"""Small CS:S matchmaking implementation using the project's existing SQLAlchemy models.

This module deliberately keeps queue processing explicit: POST /queue/process.
It is designed for a single matchmaking worker / local development first.
For multiple workers, use PostgreSQL row locks and a transaction/claiming strategy.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from itertools import combinations
import random
from typing import Optional

from sqlalchemy.orm import Session

from models import (
    QueueEntry,
    User,
    MatchRoom,
    GameServer,
    MatchReadyCheck,
    ReadyCheckPlayer,
    PartyMember,
    RankedRoomMeta,
)
from rcon import apply_match_config

READY_CHECK_TIMEOUT_SECONDS = 25

MODE_SIZES = {"1v1": 2, "wingman": 4, "5v5": 10}
MODE_ALIASES = {"1x1": "1v1", "2v2": "wingman", "2x2": "wingman", "5x5": "5v5"}

DEFUSAL_MAPS = {
    "de_dust2", "de_dust", "de_aztec", "de_inferno", "de_nuke",
    "de_train", "de_cbble", "de_chateau", "de_piranesi", "de_prodigy",
    "de_tides",
}
HOSTAGE_MAPS = {
    "cs_assault", "cs_compound", "cs_havana", "cs_italy", "cs_militia",
    "cs_office",
}
ALL_MAPS = DEFUSAL_MAPS | HOSTAGE_MAPS
MAP_GROUPS = {
    "default": ALL_MAPS,
    "all": ALL_MAPS,
    "defusal": DEFUSAL_MAPS,
    "hostage": HOSTAGE_MAPS,
}

BASE_ELO_TOLERANCE = 200
MAX_ELO_TOLERANCE = 500
ELO_EXPANSION_PER_INTERVAL = 100
WAIT_INTERVAL_SECONDS = 30
MAX_LATENCY_SPREAD_MS = 100


def normalize_mode(mode: str) -> str:
    value = (mode or "1v1").strip().lower()
    value = MODE_ALIASES.get(value, value)
    if value not in MODE_SIZES:
        raise ValueError(f"Unsupported game mode: {mode}. Use 1v1, wingman, or 5v5.")
    return value


def _wait_seconds(entry: QueueEntry, now: Optional[datetime] = None) -> float:
    now = now or datetime.utcnow()
    joined = entry.joined_at or now
    return max(0.0, (now - joined).total_seconds())


def _elo_tolerance(entry: QueueEntry, now: Optional[datetime] = None) -> int:
    intervals = int(_wait_seconds(entry, now) // WAIT_INTERVAL_SECONDS)
    return min(BASE_ELO_TOLERANCE + intervals * ELO_EXPANSION_PER_INTERVAL,
               MAX_ELO_TOLERANCE)


def _maps_for_entry(entry: QueueEntry) -> set[str]:
    group_name = (entry.map_group or "default").strip().lower()

    # Backwards compatibility with the supplied test: map_group="de_inferno"
    # means the player wants that one map, not a named pool.
    if group_name in ALL_MAPS:
        group = {group_name}
    elif group_name in MAP_GROUPS:
        group = set(MAP_GROUPS[group_name])
    else:
        # Unknown map group should not silently broaden to every map.
        return set()

    if not entry.preferred_maps:
        return group

    requested = {m.strip().lower() for m in entry.preferred_maps.split(",") if m.strip()}
    return group & requested & ALL_MAPS


def _common_maps(entries: list[QueueEntry]) -> list[str]:
    if not entries:
        return []
    common = _maps_for_entry(entries[0])
    for entry in entries[1:]:
        common &= _maps_for_entry(entry)
    return sorted(common)


def _group_is_compatible(entries: list[QueueEntry], now: Optional[datetime] = None) -> bool:
    if not entries:
        return False

    # Fairness: each player must be within their wait-expanded tolerance of
    # the group's average rating, rather than comparing only adjacent players.
    average = sum(e.elo_at_queue or 1000 for e in entries) / len(entries)
    if any(abs((e.elo_at_queue or 1000) - average) > _elo_tolerance(e, now) for e in entries):
        return False

    known_latencies = [e.latency_ms for e in entries if e.latency_ms is not None]
    if known_latencies and max(known_latencies) - min(known_latencies) > MAX_LATENCY_SPREAD_MS:
        return False

    known_regions = {e.region.strip().lower() for e in entries if e.region and e.region.strip()}
    if len(known_regions) > 1:
        return False

    return bool(_common_maps(entries))


def _select_players(entries: list[QueueEntry], count: int) -> Optional[list[QueueEntry]]:
    now = datetime.utcnow()
    # Oldest entries are considered first. For a small starter queue, exhaustive
    # combinations are easy to understand; large queues should use a smarter index.
    for candidate_tuple in combinations(entries, count):
        candidate = list(candidate_tuple)
        if _group_is_compatible(candidate, now):
            return candidate
    return None


def _balanced_teams(entries: list[QueueEntry]) -> tuple[list[QueueEntry], list[QueueEntry]]:
    """Split an even-sized roster to minimize team total-ELO difference."""
    team_size = len(entries) // 2
    anchor, *rest = entries
    best = None
    best_diff = float("inf")
    for selected in combinations(rest, team_size - 1):
        team_a = [anchor, *selected]
        a_ids = {e.id for e in team_a}
        team_b = [e for e in entries if e.id not in a_ids]
        diff = abs(sum(e.elo_at_queue or 1000 for e in team_a) -
                   sum(e.elo_at_queue or 1000 for e in team_b))
        if diff < best_diff:
            best, best_diff = (team_a, team_b), diff
    return best or (entries[:team_size], entries[team_size:])


def _public_server(server: GameServer) -> dict:
    return {"id": server.id, "name": server.name, "ip": server.ip, "port": server.port}


def find_match(db: Session, game_mode: str = "1v1") -> dict:
    """Try to form and configure one match. Queue entries stay if no match/server is available."""
    try:
        mode = normalize_mode(game_mode)
    except ValueError as exc:
        return {"matched": False, "error": str(exc)}

    required = MODE_SIZES[mode]
    entries = (db.query(QueueEntry)
               .filter(QueueEntry.game_mode == mode)
               .order_by(QueueEntry.joined_at, QueueEntry.id)
               .all())
    if len(entries) < required:
        return {"matched": False, "message": f"Waiting for {required - len(entries)} more player(s)",
                "game_mode": mode, "queue_count": len(entries), "required_players": required}

    selected = _select_players(entries, required)
    if not selected:
        return {"matched": False, "message": "No compatible group yet", "game_mode": mode,
                "queue_count": len(entries), "required_players": required}

    maps = _common_maps(selected)
    if not maps:
        return {"matched": False, "message": "Selected players have no common map"}

    user_ids = [e.user_id for e in selected]
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    if len(users) != required:
        # Stale queue rows should be cleaned up, not turned into a partial match.
        db.query(QueueEntry).filter(QueueEntry.id.in_([e.id for e in selected])).delete(synchronize_session=False)
        db.commit()
        return {"matched": False, "error": "Queue contained a missing user; stale entries removed"}
    if any(u.current_room_id is not None for u in users):
        return {"matched": False, "error": "A selected player is already assigned to a room"}

    server = (db.query(GameServer)
              .filter(GameServer.status == "available", GameServer.max_players >= required)
              .order_by(GameServer.id)
              .with_for_update()
              .first())
    if not server:
        return {"matched": False, "message": "No available server with enough slots; players remain queued"}
    if not server.ip:
        return {"matched": False, "error": f"Server {server.id} has no IP configured"}

    map_name = random.choice(maps)
    team_a, team_b = _balanced_teams(selected)
    room = MatchRoom(status="configuring", game_mode=mode, map_name=map_name,
                     bot_quota=0, game_server_id=server.id)

    # Persist a recoverable configuring state. Keep queue entries until RCON succeeds.
    try:
        db.add(room)
        db.flush()
        db.add(
            RankedRoomMeta(
                room_id=room.id,
                team_a_ids=",".join(str(e.user_id) for e in team_a),
                team_b_ids=",".join(str(e.user_id) for e in team_b),
            )
        )
        for user in users:
            user.current_room_id = room.id
        server.status = "in_use"
        server.current_room_id = room.id
        db.commit()
        db.refresh(room)
        db.refresh(server)
    except Exception:
        db.rollback()
        raise

    try:
        apply_match_config(server, map_name, mode, 0)
    except Exception as exc:
        # Keep room as failed for diagnosis; release server/users and retain queue rows.
        try:
            db.refresh(room)
            db.refresh(server)
            for user in users:
                db.refresh(user)
                if user.current_room_id == room.id:
                    user.current_room_id = None
            room.status = "failed"
            server.status = "available"
            server.current_room_id = None
            db.commit()
        except Exception:
            db.rollback()
        return {"matched": False, "error": f"Server configuration failed: {exc}", "room_id": room.id}

    try:
        # Only remove queue rows after configuration has returned successfully.
        db.query(QueueEntry).filter(QueueEntry.id.in_([e.id for e in selected])).delete(synchronize_session=False)
        room.status = "ready"
        db.commit()
    except Exception:
        db.rollback()
        # A room may have been configured but not finalized in the DB. This is a
        # recoverable inconsistency; production should reconcile it via a worker.
        return {"matched": False, "error": "Database finalization failed after server configuration",
                "room_id": room.id}

    return {
        "matched": True,
        "room_id": room.id,
        "status": "ready",
        "game_mode": mode,
        "map_name": map_name,
        "server": _public_server(server),
        "connect": f"connect {server.ip}:{server.port}",
        "steam_link": f"steam://connect/{server.ip}:{server.port}",
        "players": user_ids,
        "teams": {"A": [e.user_id for e in team_a], "B": [e.user_id for e in team_b]},
    }


def expire_stale_ready_checks(db: Session) -> None:
    """Expire timed-out pending ready checks and drop AFK players from queue."""
    now = datetime.utcnow()
    stale = (
        db.query(MatchReadyCheck)
        .filter(MatchReadyCheck.status == "pending", MatchReadyCheck.expires_at <= now)
        .all()
    )
    if not stale:
        return

    afk_user_ids: list[int] = []
    for rc in stale:
        rc.status = "expired"
        rc.resolved_at = now
        for player in rc.players:
            if player.accepted is not True:
                if player.accepted is None:
                    player.accepted = False
                afk_user_ids.append(player.user_id)

    if afk_user_ids:
        db.query(QueueEntry).filter(QueueEntry.user_id.in_(afk_user_ids)).delete(
            synchronize_session=False
        )
    db.commit()


def try_create_ready_check(db: Session, game_mode: str) -> Optional[MatchReadyCheck]:
    """Create a pending ready check when enough compatible players are queued."""
    expire_stale_ready_checks(db)

    try:
        mode = normalize_mode(game_mode)
    except ValueError:
        return None

    required = MODE_SIZES[mode]
    busy_rows = (
        db.query(ReadyCheckPlayer.user_id)
        .join(MatchReadyCheck, ReadyCheckPlayer.ready_check_id == MatchReadyCheck.id)
        .filter(MatchReadyCheck.status == "pending")
        .all()
    )
    busy_user_ids = {row[0] for row in busy_rows}

    entries = (
        db.query(QueueEntry)
        .join(User, QueueEntry.user_id == User.id)
        .filter(QueueEntry.game_mode == mode, User.current_room_id.is_(None))
        .order_by(QueueEntry.joined_at, QueueEntry.id)
        .all()
    )
    available_entries = [e for e in entries if e.user_id not in busy_user_ids]
    if len(available_entries) < required:
        return None

    selected = _select_players(available_entries, required)
    if not selected:
        return None

    maps = _common_maps(selected)
    if not maps:
        return None

    now = datetime.utcnow()
    rc = MatchReadyCheck(
        game_mode=mode,
        map_name=random.choice(maps),
        status="pending",
        expires_at=now + timedelta(seconds=READY_CHECK_TIMEOUT_SECONDS),
    )
    db.add(rc)
    db.flush()

    for entry in selected:
        db.add(ReadyCheckPlayer(ready_check_id=rc.id, user_id=entry.user_id, accepted=None))

    db.commit()
    db.refresh(rc)
    return rc


def _assign_balanced_party_teams(db: Session, users: list[User]) -> tuple[list[int], list[int]]:
    """Split matched users into Team A / Team B while keeping party members together and balancing ELO."""
    team_size = max(1, len(users) // 2)
    user_ids = [u.id for u in users]
    elo_by_id = {u.id: (u.stats.elo if u.stats else 1000) for u in users}

    memberships = (
        db.query(PartyMember)
        .filter(PartyMember.user_id.in_(user_ids))
        .all()
    ) if user_ids else []
    lobby_by_user = {m.user_id: m.lobby_id for m in memberships}

    # Group players by party lobby (solo players become 1-player groups)
    groups_map: dict[str, list[int]] = {}
    for uid in user_ids:
        lid = lobby_by_user.get(uid)
        key = f"lobby:{lid}" if lid is not None else f"solo:{uid}"
        groups_map.setdefault(key, []).append(uid)

    # Largest parties first, then highest total ELO
    groups = sorted(
        groups_map.values(),
        key=lambda g: (len(g), sum(elo_by_id.get(uid, 1000) for uid in g)),
        reverse=True,
    )

    team_a: list[int] = []
    team_b: list[int] = []
    elo_a = 0
    elo_b = 0

    for group in groups:
        g_elo = sum(elo_by_id.get(uid, 1000) for uid in group)
        can_a = len(team_a) + len(group) <= team_size
        can_b = len(team_b) + len(group) <= team_size
        if can_a and can_b:
            if len(team_a) < len(team_b) or (len(team_a) == len(team_b) and elo_a <= elo_b):
                team_a.extend(group)
                elo_a += g_elo
            else:
                team_b.extend(group)
                elo_b += g_elo
        elif can_a:
            team_a.extend(group)
            elo_a += g_elo
        elif can_b:
            team_b.extend(group)
            elo_b += g_elo
        else:
            # Fallback if group doesn't cleanly fit remaining capacity
            for uid in group:
                if len(team_a) < team_size:
                    team_a.append(uid)
                    elo_a += elo_by_id.get(uid, 1000)
                else:
                    team_b.append(uid)
                    elo_b += elo_by_id.get(uid, 1000)

    return team_a, team_b


def finalize_ready_check_room(db: Session, rc: MatchReadyCheck) -> MatchRoom:
    """Create the match room once every player in the ready check accepted."""
    if rc.room_id is not None:
        existing_room = db.query(MatchRoom).filter(MatchRoom.id == rc.room_id).first()
        if existing_room:
            return existing_room

    required = MODE_SIZES.get(rc.game_mode, 2)
    user_ids = [p.user_id for p in rc.players]
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    team_a_ids, team_b_ids = _assign_balanced_party_teams(db, users)

    server = (
        db.query(GameServer)
        .filter(GameServer.status == "available", GameServer.max_players >= required)
        .order_by(GameServer.id)
        .with_for_update()
        .first()
    )

    room = MatchRoom(
        status="ready" if (server and server.ip) else "waiting",
        game_mode=rc.game_mode,
        map_name=rc.map_name,
        bot_quota=0,
        game_server_id=server.id if server else None,
    )
    db.add(room)
    db.flush()

    db.add(
        RankedRoomMeta(
            room_id=room.id,
            team_a_ids=",".join(str(uid) for uid in team_a_ids),
            team_b_ids=",".join(str(uid) for uid in team_b_ids),
        )
    )

    for user in users:
        user.current_room_id = room.id

    if server:
        server.status = "in_use"
        server.current_room_id = room.id

    db.query(QueueEntry).filter(QueueEntry.user_id.in_(user_ids)).delete(
        synchronize_session=False
    )
    rc.status = "accepted"
    rc.resolved_at = datetime.utcnow()
    rc.room_id = room.id
    db.commit()
    db.refresh(room)

    if server and server.ip:
        try:
            apply_match_config(server, rc.map_name, rc.game_mode, 0)
        except Exception:
            pass

    return room


def serialize_ready_check(rc: MatchReadyCheck, current_user_id: int) -> dict:
    now = datetime.utcnow()
    seconds_left = (
        max(0, int((rc.expires_at - now).total_seconds()))
        if rc.status == "pending"
        else 0
    )
    accepted_count = sum(1 for p in rc.players if p.accepted is True)
    my_entry = next((p for p in rc.players if p.user_id == current_user_id), None)
    if my_entry and my_entry.accepted is True:
        my_status = "accepted"
    elif my_entry and my_entry.accepted is False:
        my_status = "declined"
    else:
        my_status = "pending"

    return {
        "id": rc.id,
        "status": rc.status,
        "game_mode": rc.game_mode,
        "map_name": rc.map_name,
        "room_id": rc.room_id,
        "accepted_count": accepted_count,
        "total_players": len(rc.players),
        "seconds_left": seconds_left,
        "my_status": my_status,
        "players": [
            {
                "user_id": p.user_id,
                "username": p.user.username if p.user else None,
                "accepted": p.accepted,
            }
            for p in rc.players
        ],
    }
