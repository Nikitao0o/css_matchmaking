import { request } from './client';
import type {
  CurrentLobbyResponse,
  LobbyInviteCreateResponse,
  LobbyInviteRespondResponse,
  LobbyMutationResponse,
} from './types';

export const LOBBY_UPDATED_EVENT = 'mm:lobby-updated';

export function emitLobbyUpdated() {
  window.dispatchEvent(new Event(LOBBY_UPDATED_EVENT));
}

export async function fetchCurrentLobby(userId: number): Promise<CurrentLobbyResponse> {
  return request<CurrentLobbyResponse>(`/lobby/current?user_id=${userId}`);
}

export async function updateLobbyMode(
  userId: number,
  gameMode: string,
): Promise<LobbyMutationResponse> {
  return request<LobbyMutationResponse>('/lobby/mode', {
    method: 'POST',
    bodyData: { user_id: userId, game_mode: gameMode },
  });
}

export async function sendLobbyInvite(
  inviterId: number,
  target: string,
  gameMode: string,
  slotIndex?: number | null,
): Promise<LobbyInviteCreateResponse> {
  return request<LobbyInviteCreateResponse>('/lobby/invite', {
    method: 'POST',
    bodyData: {
      inviter_id: inviterId,
      target,
      game_mode: gameMode,
      slot_index: slotIndex ?? null,
    },
  });
}

export async function respondToLobbyInvite(
  inviteId: number,
  userId: number,
  accept: boolean,
): Promise<LobbyInviteRespondResponse> {
  return request<LobbyInviteRespondResponse>(`/lobby/invites/${inviteId}/respond`, {
    method: 'POST',
    bodyData: { user_id: userId, accept },
  });
}

export async function cancelLobbyInvite(
  inviteId: number,
  userId: number,
): Promise<LobbyMutationResponse> {
  return request<LobbyMutationResponse>(`/lobby/invites/${inviteId}/cancel`, {
    method: 'POST',
    bodyData: { user_id: userId },
  });
}

export async function leaveLobby(userId: number): Promise<LobbyMutationResponse> {
  return request<LobbyMutationResponse>('/lobby/leave', {
    method: 'POST',
    bodyData: { user_id: userId },
  });
}

export async function kickLobbyMember(
  leaderId: number,
  targetUserId: number,
): Promise<LobbyMutationResponse> {
  return request<LobbyMutationResponse>('/lobby/kick', {
    method: 'POST',
    bodyData: { leader_id: leaderId, target_user_id: targetUserId },
  });
}
