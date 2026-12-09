import os
from fastapi import FastAPI, Depends, HTTPException, Request
from models import (
    MatchReport,
    MatchRoom,
    GameServer,
    QueueEntry,
    PlayerStats,
    User,
    MatchReadyCheck,
    RankedRoomMeta,
)
from database import Base, engine, get_db
from sqlalchemy import func
from sqlalchemy.orm import Session
from fastapi_steam import SteamAuth, SteamUser
from fastapi.middleware.cors import CORSMiddleware
from rcon import send_rcon_command
from typing import List
import datetime
from pydantic import BaseModel
from typing import Optional
from starlette.middleware.sessions import SessionMiddleware
from datetime import datetime
from rcon import send_rcon_command, apply_match_config
from fastapi.responses import RedirectResponse

app = FastAPI()
from queue_routes import router as queue_router
from lobby_routes import router as lobby_router
app.include_router(queue_router)
app.include_router(lobby_router)

Base.metadata.create_all(bind=engine)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://100.90.164.67:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Must be reachable by remote users and match the callback URL registered with Steam.
# For remote testing, set STEAM_REDIRECT_URI to your public/reachable API callback URL,
# e.g. https://your-domain.example/auth/callback (or your actual API host/port).
steam = SteamAuth(
    api_key=os.getenv("STEAM_API_KEY"),
    redirect_uri=os.getenv("STEAM_REDIRECT_URI", "http://localhost:8000/auth/callback"),
)

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET", "dev-secret-change-me"),
)

waiting_players: List[dict] = []


# ---------- Sourcemod reporting ----------

@app.post("/api/report")
async def report_match_data(report: MatchReport):
    return {"ok": True, "roomId": report.roomId, "event": report.event}


# ---------- Auth ----------

@app.get("/auth/steam/login")
@app.get("/login")
async def login(request: Request):
    token = steam.generate_state()
    request.session["steam_state"] = token
    return steam.redirect(state=token)


@app.get("/auth/callback")
async def callback(request: Request, db: Session = Depends(get_db)):
    steam_username = None
    steam_avatar = None
    steam_country = None

    try:
        user: SteamUser = await steam.authenticate(
            request,
            state=request.session["steam_state"],
        )
        steam_id = user.steam_id
        steam_username = user.personaname
        steam_avatar = user.avatar_full or user.avatar
        steam_country = user.loccountrycode.upper()[:2] if user.loccountrycode else None
    except Exception as e:
        # Fallback: extract SteamID directly from the OpenID callback
        # The library already validated the signature before failing on the summary fetch
        claimed_id = request.query_params.get("openid.claimed_id", "")
        steam_id = claimed_id.split("/")[-1] if claimed_id else None
        if not steam_id:
            raise HTTPException(400, f"Steam authentication failed: {e}")

    existing = db.query(User).filter(User.steam_id == steam_id).first()
    if not existing:
        new_user = User(
            steam_id=steam_id,
            username=steam_username or f"Player_{steam_id[-6:]}",
            avatar_url=steam_avatar,
            country=steam_country,
        )
        db.add(new_user)
        db.flush()
        db.add(PlayerStats(user_id=new_user.id))
        db.commit()
        db.refresh(new_user)
        existing = new_user
    elif not existing.stats:
        db.add(PlayerStats(user_id=existing.id))

    existing.last_played = datetime.utcnow()
    db.commit()

    # Must be the URL that remote users can actually open; do not leave this at localhost
    # when testing Steam login from another device.
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    return RedirectResponse(
        url=f"{frontend_url}/?user_id={existing.id}&steam_id={existing.steam_id}",
        status_code=302,
    )

class ProfileUpdate(BaseModel):
    username: Optional[str] = None
    avatar_url: Optional[str] = None
    country: Optional[str] = None

@app.patch("/profile/{user_id}")
def update_profile(user_id: int, update: ProfileUpdate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")

    if update.username is not None:
        # Optional: enforce uniqueness
        clash = db.query(User).filter(User.username == update.username, User.id != user_id).first()
        if clash:
            raise HTTPException(400, "Username already taken")
        user.username = update.username

    if update.avatar_url is not None:
        user.avatar_url = update.avatar_url

    if update.country is not None:
        user.country = update.country.upper()[:2]  # ISO 3166-1 alpha-2

    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "steam_id": user.steam_id,
        "username": user.username,
        "avatar_url": user.avatar_url,
        "country": user.country,
        "last_played": user.last_played,
    }


@app.post("/dev/create-user")
async def dev_create_user(
    username: str = "DevPlayer",
    avatar_url: str = None,
    country: str = None,
    db: Session = Depends(get_db),
):
    if os.getenv("ENV", "dev") == "production":
        raise HTTPException(403, "Dev endpoint disabled")

    fake_steam_id = f"7656119{int.from_bytes(os.urandom(5), 'big') % 10**10:010d}"
    existing = db.query(User).filter(User.steam_id == fake_steam_id).first()
    if existing:
        return {"steam_id": existing.steam_id, "user_id": existing.id}

    user = User(
        steam_id=fake_steam_id,
        username=username,
        avatar_url=avatar_url,
        country=country.upper()[:2] if country else None,
    )

    db.add(user)
    db.commit()
    db.refresh(user)
    return {"steam_id": user.steam_id, "user_id": user.id}

from models import User

@app.post("/dev/login")
async def dev_login(user_id: int, db: Session = Depends(get_db)):
    """
    DEV ONLY: return identity for a specific user_id.
    Disabled when ENV=production.
    """
    if os.getenv("ENV", "dev") == "production":
        raise HTTPException(403, "Dev endpoint disabled")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")

    return {
        "user_id": user.id,
        "steam_id": user.steam_id,
        "username": user.username,
    }


def _is_ranked_room(room_id: Optional[int], db: Session) -> bool:
    if not room_id:
        return False
    if db.query(RankedRoomMeta.id).filter(RankedRoomMeta.room_id == room_id).first():
        return True
    if db.query(MatchReadyCheck.id).filter(MatchReadyCheck.room_id == room_id).first():
        return True
    return False


def _parse_id_csv(raw: Optional[str]) -> list[int]:
    if not raw:
        return []
    result: list[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            result.append(int(cleaned))
    return result


def _serialize_user_profile(user: User, db: Session) -> dict:
    # if no stats of already created user id db
    if not user.stats:
        user.stats = PlayerStats()
        db.add(user.stats)
        db.commit()
        db.refresh(user)
    return {
        "id": user.id,
        "steam_id": user.steam_id,
        "username": user.username,
        "avatar_url": user.avatar_url,
        "country": user.country,
        "joined_at": user.created_at,
        "last_played": user.last_played,
        "steam_link": f"https://steamcommunity.com/profiles/{user.steam_id}",
        "current_room_id": user.current_room_id,
        "current_room_is_ranked": _is_ranked_room(user.current_room_id, db),
        "elo": user.stats.elo if user.stats else 1000,
        "matches_played": user.stats.matches_played if user.stats else 0,
        "wins": user.stats.wins if user.stats else 0,
        "losses": user.stats.losses if user.stats else 0,
    }


@app.get("/profile/by-name/{username}")
def get_profile_by_name(username: str, db: Session = Depends(get_db)):
    cleaned = username.strip()
    user = (
        db.query(User)
        .filter(func.lower(User.username) == cleaned.lower())
        .first()
    )
    if not user:
        raise HTTPException(404, "User not found")
    return _serialize_user_profile(user, db)


@app.get("/profile/{user_id}")
def get_profile(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    return _serialize_user_profile(user, db)


# ---------- Rooms ----------

@app.post("/rooms/create")
def create_room(user_id: int, game_mode: str = "1v1", map_name: str = "de_dust2", db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    if user.current_room_id is not None:
        raise HTTPException(400, "You are already in a room")

    room = MatchRoom(game_mode=game_mode, map_name=map_name, status="waiting")
    db.add(room)
    db.commit()
    db.refresh(room)

    user.current_room_id = room.id
    db.commit()

    return {"room_id": room.id, "status": room.status}


@app.post("/rooms/{room_id}/join")
def join_room(room_id: int, user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    if user.current_room_id is not None:
        raise HTTPException(400, "You are already in a room")

    room = db.query(MatchRoom).filter(MatchRoom.id == room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if _is_ranked_room(room.id, db):
        raise HTTPException(403, "Управление состоянием рейтингового матча недоступно игрокам")
    if room.status != "waiting":
        raise HTTPException(400, "Room is not accepting players")

    max_players = 2 if room.game_mode == "1v1" else 10
    if len(room.players) >= max_players:
        raise HTTPException(400, "Room is full")

    user.current_room_id = room.id
    db.commit()

    if len(room.players) + 1 >= max_players:
        room.status = "ready"
        db.commit()

    return {"room_id": room.id, "status": room.status}


@app.post("/rooms/{room_id}/leave")
def leave_room(room_id: int, user_id: int, db: Session = Depends(get_db)):
    if _is_ranked_room(room_id, db):
        raise HTTPException(403, "Управление состоянием рейтингового матча недоступно игрокам")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.current_room_id != room_id:
        raise HTTPException(400, "You are not in this room")

    user.current_room_id = None
    db.commit()

    room = db.query(MatchRoom).filter(MatchRoom.id == room_id).first()
    if room and len(room.players) == 0:
        db.delete(room)
        db.commit()

    return {"ok": True}


@app.get("/rooms/{room_id}")
def get_room(room_id: int, db: Session = Depends(get_db)):
    room = db.query(MatchRoom).filter(MatchRoom.id == room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")

    server = room.game_server
    ranked_meta = db.query(RankedRoomMeta).filter(RankedRoomMeta.room_id == room.id).first()
    is_ranked = ranked_meta is not None or _is_ranked_room(room.id, db)

    team_a_ids = _parse_id_csv(ranked_meta.team_a_ids) if ranked_meta else []
    team_b_ids = _parse_id_csv(ranked_meta.team_b_ids) if ranked_meta else []
    team_a_set = set(team_a_ids)
    team_b_set = set(team_b_ids)

    # Also include players from ranked_meta if the match already finished and players were detached
    room_users = list(room.players)
    if is_ranked and not room_users and (team_a_ids or team_b_ids):
        ordered_ids = team_a_ids + team_b_ids
        users_by_id = {
            u.id: u for u in db.query(User).filter(User.id.in_(ordered_ids)).all()
        }
        room_users = [users_by_id[uid] for uid in ordered_ids if uid in users_by_id]

    if not team_a_set and not team_b_set and room_users:
        half = (len(room_users) + 1) // 2
        team_a_ids = [u.id for u in room_users[:half]]
        team_b_ids = [u.id for u in room_users[half:]]
        team_a_set = set(team_a_ids)
        team_b_set = set(team_b_ids)

    serialized_players = []
    for p in room_users:
        stats = p.stats
        team_label = "A" if p.id in team_a_set else ("B" if p.id in team_b_set else None)
        serialized_players.append({
            "id": p.id,
            "username": p.username or f"Player_{p.id}",
            "elo": stats.elo if stats else 1000,
            "matches_played": stats.matches_played if stats else 0,
            "wins": stats.wins if stats else 0,
            "losses": stats.losses if stats else 0,
            "country": p.country,
            "avatar_url": p.avatar_url,
            "team": team_label,
        })

    return {
        "id": room.id,
        "status": room.status,
        "game_mode": room.game_mode,
        "map_name": room.map_name,
        "bot_quota": room.bot_quota,
        "is_ranked": is_ranked,
        "created_at": room.created_at.isoformat() if room.created_at else None,
        "server": {
            "id": server.id,
            "name": server.name,
            "ip": server.ip,
            "port": server.port,
            "region": server.region,
        } if server else None,
        "connect": f"connect {server.ip}:{server.port}" if server else None,
        "steam_link": f"steam://connect/{server.ip}:{server.port}" if server else None,
        "players": serialized_players,
        "teams": {"A": team_a_ids, "B": team_b_ids},
    }

@app.get("/servers")
def list_servers(db: Session = Depends(get_db)):
    servers = db.query(GameServer).filter(GameServer.status != "offline").all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "ip":s.ip,
            "port":s.port,
            "rcon pwd":s.rcon_password,
            "region": s.region,
            "status": s.status,
            "players": 0,  # populated later via A2S query
        }
        for s in servers
    ]

@app.post("/servers/{server_id}/heartbeat")
def server_heartbeat(server_id: int, db: Session = Depends(get_db)):
    server = db.query(GameServer).filter(GameServer.id == server_id).first()
    if not server:
        raise HTTPException(404, "Server not found")
    server.last_heartbeat = datetime.utcnow()
    db.commit()
    return {"ok": True}

@app.post("/dev/seed-server")# add server as debug
def seed_server(db: Session = Depends(get_db)):
    existing = db.query(GameServer).first()
    if existing:
        return {"message": "Server already exists"}
    server = GameServer(
        name="css-01",
        ip=os.getenv("RCON_HOST"),
        port=int(os.getenv("RCON_PORT", "27015")),
        rcon_password=os.getenv("RCON_PASSWORD"),
        region="local",
    )
    db.add(server)
    db.commit()
    return {"server_id": server.id}

@app.post("/dev/reset-state")
def dev_reset_state(db: Session = Depends(get_db)):
    if os.getenv("ENV", "dev") == "production":
        raise HTTPException(403, "Dev endpoint disabled")

    from models import (
        User,
        MatchRoom,
        GameServer,
        QueueEntry,
        MatchReadyCheck,
        ReadyCheckPlayer,
        PartyInvite,
        PartyMember,
        PartyLobby,
        RankedRoomMeta,
    )

    # 0. Clear lobbies, invites, ready checks and ranked room metadata
    db.query(PartyInvite).delete(synchronize_session=False)
    db.query(PartyMember).delete(synchronize_session=False)
    db.query(PartyLobby).delete(synchronize_session=False)
    db.query(ReadyCheckPlayer).delete(synchronize_session=False)
    db.query(MatchReadyCheck).delete(synchronize_session=False)
    db.query(RankedRoomMeta).delete(synchronize_session=False)
    db.commit()

    # 1. Detach players from rooms
    detached = db.query(User).filter(User.current_room_id.isnot(None)).update(
        {User.current_room_id: None}, synchronize_session=False
    )
    db.commit()

    # 2. Clear the queue
    queue_cleared = db.query(QueueEntry).delete(synchronize_session=False)
    db.commit()

    # 3. Free game servers BEFORE deleting rooms
    servers_freed = db.query(GameServer).update(
        {GameServer.status: "available", GameServer.current_room_id: None},
        synchronize_session=False,
    )
    db.commit()

    # 4. Delete rooms last
    rooms_cleared = db.query(MatchRoom).delete(synchronize_session=False)
    db.commit()

    return {
        "players_detached": detached,
        "queue_cleared": queue_cleared,
        "rooms_cleared": rooms_cleared,
        "servers_freed": servers_freed,
    }

    # ---------- Match lifecycle ----------

@app.post("/rooms/{room_id}/end")
def end_match_endpoint(room_id: int, db: Session = Depends(get_db)):
    room = db.query(MatchRoom).filter(MatchRoom.id == room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if _is_ranked_room(room.id, db):
        raise HTTPException(403, "Управление состоянием рейтингового матча недоступно игрокам")

    room.status = "finished"
    for player in room.players:
        player.current_room_id = None

    if room.game_server:
        send_rcon_command(room.game_server, "bot_kick")
        send_rcon_command(room.game_server, "changelevel de_dust2")
        room.game_server.status = "available"
        room.game_server.current_room_id = None

    db.commit()
    return {"status": "finished"}


@app.get("/rooms/{room_id}/connect")
def connect_command(room_id: int, db: Session = Depends(get_db)):
    room = db.query(MatchRoom).filter(MatchRoom.id == room_id).first()
    if not room or not room.game_server:
        raise HTTPException(404, "Room or server not ready")
    server = room.game_server
    return {
        "connect": f"connect {server.ip}:{server.port}",
        "steam_link": f"steam://connect/{server.ip}:{server.port}",
    }


@app.post("/rooms/{room_id}/start")
def start_match_endpoint(
    room_id: int,
    map_name: str = "de_dust2",
    game_mode: str = "1v1",
    bot_quota: int = 0,
    db: Session = Depends(get_db),
):
    room = db.query(MatchRoom).filter(MatchRoom.id == room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if _is_ranked_room(room.id, db):
        raise HTTPException(403, "Управление состоянием рейтингового матча недоступно игрокам")
    if not room.game_server:
        raise HTTPException(400, "Room has no assigned game server")

    room.map_name = map_name
    room.game_mode = game_mode
    room.bot_quota = bot_quota
    room.status = "in_progress"
    db.commit()

    rcon_results = apply_match_config(room.game_server, map_name, game_mode, bot_quota)
    server = room.game_server
    return {
        "status": "started",
        "connect": f"connect {server.ip}:{server.port}",
        "rcon": rcon_results,
    }