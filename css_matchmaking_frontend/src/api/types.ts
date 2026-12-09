export interface UserProfileResponse {
  id: number;
  username: string;
  elo: number;
  matches_played: number;
  wins: number;
  losses: number;
  country?: string | null;
  avatar_url?: string | null;
  current_room_id?: number | null;
  current_room_is_ranked?: boolean;
  last_played?: string | null;
}

export interface ProfileUpdateRequest {
  username?: string;
  avatar_url?: string;
  country?: string;
}

export interface DevLoginResponse {
  user_id: number;
  steam_id: string;
  username: string;
}

export interface DevCreateUserResponse {
  user_id: number;
  steam_id: string;
}

export interface RoomPlayer {
  id: number;
  username: string;
  elo?: number;
  matches_played?: number;
  wins?: number;
  losses?: number;
  country?: string | null;
  avatar_url?: string | null;
  team?: 'A' | 'B' | null;
}

export interface RoomServerInfo {
  id: number;
  name: string;
  ip: string;
  port: number;
  region?: string | null;
}

export interface RoomResponse {
  id: number;
  status: string;
  game_mode: string;
  map_name: string;
  bot_quota: number;
  is_ranked?: boolean;
  created_at?: string | null;
  server?: RoomServerInfo | null;
  connect?: string | null;
  steam_link?: string | null;
  players: RoomPlayer[];
  teams?: {
    A: number[];
    B: number[];
  };
}

export interface RoomMutationResponse {
  room_id: number;
  status: string;
}

export interface ConnectCommandResponse {
  connect: string;
}

export interface JoinQueueRequest {
  user_id: number;
  game_mode: string;
  map_group: string;
  preferred_maps: string | null;
  latency_ms: number | null;
}

export interface JoinQueueResponse {
  queued: boolean;
  queue_size: number;
}

export interface LeaveQueueResponse {
  left: boolean;
}

export interface QueueStatusPlayer {
  user_id: number;
  elo: number;
  waiting_s: number;
}

export interface QueueStatusResponse {
  game_mode: string;
  count: number;
  required_players?: number;
  players_needed?: number;
  players: QueueStatusPlayer[];
}

export interface ReadyCheckPlayer {
  user_id: number;
  username: string | null;
  accepted: boolean | null;
}

export interface ReadyCheckData {
  id: number;
  status: 'pending' | 'accepted' | 'declined' | 'expired';
  game_mode: string;
  map_name: string;
  room_id: number | null;
  accepted_count: number;
  total_players: number;
  seconds_left: number;
  my_status: 'pending' | 'accepted' | 'declined';
  players: ReadyCheckPlayer[];
}

export interface ReadyCheckResponse {
  has_ready_check: boolean;
  ready_check: ReadyCheckData | null;
}

export interface MatchHistoryItem {
  id: number | string;
  map_name: string;
  game_mode: string;
  result?: string;
  score?: string;
  played_at?: string;
}

export interface LeaderboardEntry {
  id: number;
  username: string;
  elo: number;
  matches_played: number;
  wins: number;
  losses: number;
}

export interface GameServerInfo {
  id: number;
  name: string;
  ip: string;
  port: number;
  region: string | null;
  status: string;
  players: number;
}

export interface NotificationItem {
  id: number | string;
  title: string;
  message: string;
  created_at?: string;
  read: boolean;
}

export interface LobbyMember {
  user_id: number;
  username: string;
  elo: number;
  matches_played: number;
  wins: number;
  losses: number;
  country?: string | null;
  avatar_url?: string | null;
  current_room_id?: number | null;
  slot_index: number | null;
  is_leader: boolean;
}

export interface LobbyInvite {
  id: number;
  lobby_id: number;
  inviter_id: number;
  inviter_username: string;
  inviter_elo: number;
  invitee_id: number;
  invitee_username: string;
  invitee_elo: number;
  invitee_country?: string | null;
  slot_index: number | null;
  game_mode: string;
  member_count: number;
  max_players: number;
  status: 'pending' | 'accepted' | 'declined' | 'cancelled' | 'expired';
  created_at?: string | null;
  expires_at?: string | null;
  seconds_left: number;
}

export interface PartyLobbyData {
  id: number;
  leader_id: number;
  game_mode: string;
  max_players: number;
  members: LobbyMember[];
  pending_invites: LobbyInvite[];
}

export interface CurrentLobbyResponse {
  lobby: PartyLobbyData | null;
  incoming_invites: LobbyInvite[];
}

export interface LobbyMutationResponse {
  lobby: PartyLobbyData | null;
}

export interface LobbyInviteCreateResponse {
  invite: LobbyInvite;
  lobby: PartyLobbyData;
}

export interface LobbyInviteRespondResponse {
  status: 'accepted' | 'declined';
  lobby: PartyLobbyData | null;
}
