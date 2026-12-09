import Check from '@mui/icons-material/Check';
import Close from '@mui/icons-material/Close';
import GroupAddOutlined from '@mui/icons-material/GroupAddOutlined';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogContent from '@mui/material/DialogContent';
import Snackbar from '@mui/material/Snackbar';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  emitLobbyUpdated,
  fetchCurrentLobby,
  LOBBY_UPDATED_EVENT,
  respondToLobbyInvite,
  type LobbyInvite,
} from '@/api';
import { useAuth } from '@/auth/AuthContext';
import PlayerAvatar from '@/components/PlayerAvatar';
import { paths } from '@/router/paths';
import { colors } from '@/theme';
import { fmt } from '@/utils/format';

const MODE_LABELS: Record<string, string> = {
  '1v1': '1х1 Дуэль',
  '2v2': '2х2 Напарники',
  wingman: '2х2 Напарники',
  '5v5': '5х5 Соревновательный',
};

function playInviteSound() {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    const notes = [523.25, 659.25]; // C5 -> E5
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, now + idx * 0.12);
      gain.gain.setValueAtTime(0.001, now + idx * 0.12);
      gain.gain.exponentialRampToValueAtTime(0.14, now + idx * 0.12 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.12 + 0.22);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.12);
      osc.stop(now + idx * 0.12 + 0.24);
    });
  } catch {
    // Браузер может блокировать автовоспроизведение звука до первого клика
  }
}

export default function LobbyInviteDialog() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [incomingInvites, setIncomingInvites] = useState<LobbyInvite[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const seenInviteIds = useRef<Set<number>>(new Set());

  useEffect(() => {
    if (!user?.id || user.current_room_id !== null) {
      setIncomingInvites([]);
      return;
    }

    let active = true;
    let inFlight = false;

    const poll = async () => {
      if (!active || inFlight) return;
      inFlight = true;
      try {
        const res = await fetchCurrentLobby(user.id);
        if (!active) return;

        const invites = res.incoming_invites ?? [];
        for (const inv of invites) {
          if (!seenInviteIds.current.has(inv.id)) {
            seenInviteIds.current.add(inv.id);
            playInviteSound();
          }
        }
        setIncomingInvites(invites);
      } catch {
        // Ошибки сети логируются в API-клиенте
      } finally {
        inFlight = false;
      }
    };

    const onUpdated = () => {
      void poll();
    };

    void poll();
    const intervalId = window.setInterval(() => {
      void poll();
    }, 2500);

    window.addEventListener(LOBBY_UPDATED_EVENT, onUpdated);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener(LOBBY_UPDATED_EVENT, onUpdated);
    };
  }, [user?.id, user?.current_room_id]);

  const activeInvite = incomingInvites[0] ?? null;
  const open = Boolean(user && user.current_room_id === null && activeInvite);

  const handleRespond = async (accept: boolean) => {
    if (!user?.id || !activeInvite || submitting) return;
    setSubmitting(true);
    try {
      await respondToLobbyInvite(activeInvite.id, user.id, accept);
      setIncomingInvites((prev) => prev.filter((inv) => inv.id !== activeInvite.id));
      emitLobbyUpdated();
      if (accept) {
        setToast(`Вы присоединились к лобби ${activeInvite.inviter_username}`);
        navigate(paths.matchmaking);
      } else {
        setToast('Приглашение в лобби отклонено');
      }
    } catch (err: unknown) {
      setToast(err instanceof Error ? err.message : 'Не удалось обработать приглашение');
      setIncomingInvites((prev) => prev.filter((inv) => inv.id !== activeInvite.id));
      emitLobbyUpdated();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <Dialog
        open={open}
        maxWidth="xs"
        fullWidth
        slotProps={{
          paper: {
            sx: {
              bgcolor: '#141418',
              border: `2px solid ${colors.primary}`,
              borderRadius: 2.5,
              boxShadow: '0 0 36px rgba(255, 85, 0, 0.3), 0 18px 50px rgba(0, 0, 0, 0.85)',
              overflow: 'hidden',
            },
          },
        }}
      >
        {activeInvite && (
          <DialogContent sx={{ p: 3.5, textAlign: 'center' }}>
            <Box
              sx={{
                width: 56,
                height: 56,
                mx: 'auto',
                mb: 2,
                borderRadius: '50%',
                bgcolor: 'rgba(255, 85, 0, 0.14)',
                border: `1.5px solid ${colors.primary}`,
                color: colors.primary,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <GroupAddOutlined sx={{ fontSize: 28 }} />
            </Box>

            <Typography
              sx={{
                fontSize: 11,
                fontWeight: 800,
                color: colors.primary,
                textTransform: 'uppercase',
                letterSpacing: '0.1em',
                mb: 0.75,
              }}
            >
              Приглашение в лобби
            </Typography>

            <Typography sx={{ fontSize: 20, fontWeight: 800, color: '#FFFFFF', mb: 2 }}>
              {activeInvite.inviter_username} приглашает вас в команду
            </Typography>

            <Box
              sx={{
                bgcolor: '#1B1B21',
                border: 1,
                borderColor: colors.border,
                borderRadius: 1.5,
                p: 2,
                mb: 3,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 2,
                textAlign: 'left',
              }}
            >
              <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', minWidth: 0 }}>
                <PlayerAvatar
                  initials={activeInvite.inviter_username.slice(0, 2).toUpperCase()}
                  size={40}
                  sx={{ border: `1.5px solid ${colors.primary}`, borderRadius: '50%' }}
                />
                <Box sx={{ minWidth: 0 }}>
                  <Typography
                    sx={{
                      fontSize: 14,
                      fontWeight: 700,
                      color: '#FFFFFF',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {activeInvite.inviter_username}
                  </Typography>
                  <Typography variant="caption" sx={{ color: colors.textSecondary }}>
                    {fmt.format(activeInvite.inviter_elo)} ELO
                  </Typography>
                </Box>
              </Stack>

              <Box sx={{ textAlign: 'right', flexShrink: 0 }}>
                <Typography sx={{ fontSize: 12, fontWeight: 800, color: colors.primary }}>
                  {MODE_LABELS[activeInvite.game_mode] ?? activeInvite.game_mode}
                </Typography>
                <Typography variant="caption" sx={{ color: colors.textSecondary }}>
                  Игроков: {activeInvite.member_count} / {activeInvite.max_players}
                </Typography>
              </Box>
            </Box>

            <Stack direction="row" spacing={1.5}>
              <Button
                variant="outlined"
                fullWidth
                size="large"
                disabled={submitting}
                startIcon={<Close />}
                onClick={() => void handleRespond(false)}
                sx={{ minHeight: 44, fontWeight: 700 }}
              >
                Отклонить
              </Button>
              <Button
                variant="contained"
                fullWidth
                size="large"
                disabled={submitting}
                startIcon={<Check />}
                onClick={() => void handleRespond(true)}
                sx={{ minHeight: 44, fontWeight: 800 }}
              >
                Принять
              </Button>
            </Stack>
          </DialogContent>
        )}
      </Dialog>

      <Snackbar
        open={toast !== null}
        autoHideDuration={3000}
        onClose={() => setToast(null)}
        message={toast}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      />
    </>
  );
}
