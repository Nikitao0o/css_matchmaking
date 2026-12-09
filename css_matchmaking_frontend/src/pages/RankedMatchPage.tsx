import ContentCopy from '@mui/icons-material/ContentCopy';
import EmojiEvents from '@mui/icons-material/EmojiEvents';
import OpenInNew from '@mui/icons-material/OpenInNew';
import PublicOutlined from '@mui/icons-material/PublicOutlined';
import SportsEsportsOutlined from '@mui/icons-material/SportsEsportsOutlined';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import IconButton from '@mui/material/IconButton';
import Link from '@mui/material/Link';
import Snackbar from '@mui/material/Snackbar';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useEffect, useMemo, useState } from 'react';
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom';
import { fetchConnectCommand, fetchRoom, type RoomPlayer, type RoomResponse } from '@/api';
import { useAuth } from '@/auth/AuthContext';
import KeyValueList from '@/components/KeyValueList';
import PlayerAvatar from '@/components/PlayerAvatar';
import { MAP_POOL } from '@/constants/maps';
import { paths } from '@/router/paths';
import { colors } from '@/theme';
import { buildPlayerFromProfile } from '@/utils/elo';
import { fmt } from '@/utils/format';

interface StatusMeta {
  label: string;
  color: string;
  bg: string;
  border: string;
}

const MODE_INFO: Record<string, { short: string; label: string; teamSize: number }> = {
  '1v1': { short: '1х1', label: '1х1 Дуэль', teamSize: 1 },
  '2v2': { short: '2х2', label: '2х2 Напарники', teamSize: 2 },
  wingman: { short: '2х2', label: '2х2 Напарники', teamSize: 2 },
  '5v5': { short: '5х5', label: '5х5 Соревновательный', teamSize: 5 },
};

function getStatusMeta(status: string): StatusMeta {
  switch (status.toLowerCase()) {
    case 'ready':
      return {
        label: 'СЕРВЕР ГОТОВ',
        color: colors.primary,
        bg: 'rgba(255, 85, 0, 0.14)',
        border: 'rgba(255, 85, 0, 0.45)',
      };
    case 'in_progress':
    case 'live':
      return {
        label: 'ИДЁТ МАТЧ',
        color: colors.success,
        bg: 'rgba(34, 197, 94, 0.14)',
        border: 'rgba(34, 197, 94, 0.45)',
      };
    case 'finished':
      return {
        label: 'МАТЧ ЗАВЕРШЁН',
        color: colors.textSecondary,
        bg: 'rgba(255, 255, 255, 0.06)',
        border: colors.border,
      };
    case 'failed':
      return {
        label: 'ОШИБКА СЕРВЕРА',
        color: colors.danger,
        bg: 'rgba(239, 68, 68, 0.14)',
        border: 'rgba(239, 68, 68, 0.45)',
      };
    default:
      return {
        label: 'ПОДГОТОВКА СЕРВЕРА',
        color: colors.warning,
        bg: 'rgba(245, 158, 11, 0.14)',
        border: 'rgba(245, 158, 11, 0.45)',
      };
  }
}

function getAverageElo(players: RoomPlayer[]): number {
  if (players.length === 0) return 0;
  const total = players.reduce((sum, p) => sum + (p.elo ?? 1000), 0);
  return Math.round(total / players.length);
}

interface TeamColumnProps {
  title: string;
  accentColor: string;
  players: RoomPlayer[];
  teamSize: number;
  currentUserId?: number;
}

function TeamColumn({ title, accentColor, players, teamSize, currentUserId }: TeamColumnProps) {
  const avgElo = getAverageElo(players);
  const emptySlotsCount = Math.max(0, teamSize - players.length);

  return (
    <Box
      sx={{
        bgcolor: colors.panel,
        border: 1,
        borderColor: colors.border,
        borderRadius: 2,
        overflow: 'hidden',
        boxShadow: '0 6px 24px rgba(0, 0, 0, 0.35)',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* Team header */}
      <Box
        sx={{
          px: 2.25,
          py: 1.75,
          borderBottom: 1,
          borderColor: colors.border,
          borderTop: `3px solid ${accentColor}`,
          bgcolor: '#151519',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 1.5,
        }}
      >
        <Box>
          <Typography
            sx={{
              fontSize: 14,
              fontWeight: 900,
              color: '#FFFFFF',
              textTransform: 'uppercase',
              letterSpacing: '0.06em',
              lineHeight: 1.2,
            }}
          >
            {title}
          </Typography>
          <Typography variant="caption" sx={{ color: colors.textSecondary, fontSize: 11 }}>
            Игроков: {players.length} / {teamSize}
          </Typography>
        </Box>

        {players.length > 0 && (
          <Box
            sx={{
              px: 1.25,
              py: 0.4,
              borderRadius: '4px',
              bgcolor: 'rgba(255, 255, 255, 0.05)',
              border: 1,
              borderColor: 'rgba(255, 255, 255, 0.08)',
              textAlign: 'right',
            }}
          >
            <Typography sx={{ fontSize: 10, fontWeight: 700, color: colors.muted, textTransform: 'uppercase', lineHeight: 1 }}>
              Средний ELO
            </Typography>
            <Typography sx={{ fontSize: 13, fontWeight: 800, color: '#FFFFFF', lineHeight: 1.3 }}>
              {fmt.format(avgElo)}
            </Typography>
          </Box>
        )}
      </Box>

      {/* Player cards */}
      <Stack spacing={1.25} sx={{ p: 2, flex: 1 }}>
        {players.map((rawPlayer) => {
          const built = buildPlayerFromProfile({
            id: rawPlayer.id,
            username: rawPlayer.username,
            elo: rawPlayer.elo ?? 1000,
            matches_played: rawPlayer.matches_played ?? 0,
            wins: rawPlayer.wins ?? 0,
            losses: rawPlayer.losses ?? 0,
            country: rawPlayer.country,
            avatar_url: rawPlayer.avatar_url,
          });
          const isYou = rawPlayer.id === currentUserId;
          const matchesPlayed = rawPlayer.matches_played ?? 0;
          const wins = rawPlayer.wins ?? 0;
          const winRate = matchesPlayed > 0 ? Math.round((wins / matchesPlayed) * 100) : null;

          return (
            <Box
              key={rawPlayer.id}
              sx={{
                p: 1.5,
                borderRadius: 1.5,
                bgcolor: isYou ? 'rgba(255, 85, 0, 0.09)' : '#141418',
                border: isYou ? `1.5px solid ${colors.primary}` : `1px solid ${colors.border}`,
                boxShadow: isYou ? '0 0 16px rgba(255, 85, 0, 0.16)' : 'none',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 1.5,
                transition: 'border-color 0.15s ease',
                '&:hover': {
                  borderColor: isYou ? colors.primary : '#3F3F46',
                },
              }}
            >
              <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center', minWidth: 0 }}>
                <Box sx={{ position: 'relative', display: 'inline-flex', flexShrink: 0 }}>
                  <PlayerAvatar
                    initials={built.initials}
                    size={42}
                    sx={{
                      border: `2px solid ${built.level === 10 ? '#EF4444' : colors.primary}`,
                      borderRadius: '50%',
                      fontSize: 14,
                    }}
                  />
                  <Box
                    sx={{
                      position: 'absolute',
                      bottom: -5,
                      left: '50%',
                      transform: 'translateX(-50%)',
                      minWidth: 20,
                      px: 0.5,
                      py: 0.1,
                      bgcolor: built.level === 10 ? '#EF4444' : colors.primary,
                      color: '#FFFFFF',
                      fontSize: 9,
                      fontWeight: 900,
                      borderRadius: '999px',
                      border: '2px solid #141418',
                      textAlign: 'center',
                      lineHeight: 1.1,
                    }}
                  >
                    {built.level}
                  </Box>
                </Box>

                <Box sx={{ minWidth: 0 }}>
                  <Stack direction="row" spacing={0.75} sx={{ alignItems: 'center' }}>
                    <Link
                      component={RouterLink}
                      to={paths.player(encodeURIComponent(built.name))}
                      color="#FFFFFF"
                      underline="hover"
                      sx={{
                        fontWeight: 700,
                        fontSize: 14,
                        lineHeight: 1.25,
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {built.name}
                    </Link>
                    {isYou && (
                      <Box
                        component="span"
                        sx={{
                          px: 0.65,
                          py: 0.1,
                          borderRadius: '3px',
                          bgcolor: 'rgba(255, 85, 0, 0.2)',
                          color: colors.primary,
                          fontSize: 10,
                          fontWeight: 800,
                          flexShrink: 0,
                        }}
                      >
                        ВЫ
                      </Box>
                    )}
                  </Stack>

                  <Typography variant="caption" sx={{ color: colors.textSecondary, fontSize: 11, display: 'block', mt: 0.2 }}>
                    {built.countryCode} · {built.country}
                  </Typography>
                </Box>
              </Stack>

              <Box sx={{ textAlign: 'right', flexShrink: 0 }}>
                <Typography sx={{ fontSize: 13, fontWeight: 800, color: '#FFFFFF', lineHeight: 1.2 }}>
                  {fmt.format(built.elo)}{' '}
                  <Box component="span" sx={{ color: colors.primary, fontSize: 11 }}>
                    ELO
                  </Box>
                </Typography>
                <Typography variant="caption" sx={{ color: colors.muted, fontSize: 11, display: 'block', mt: 0.2 }}>
                  {winRate !== null ? `${winRate}% WR · ${matchesPlayed} м.` : '0 матчей'}
                </Typography>
              </Box>
            </Box>
          );
        })}

        {Array.from({ length: emptySlotsCount }).map((_, idx) => (
          <Box
            key={`empty-${idx}`}
            sx={{
              p: 1.75,
              borderRadius: 1.5,
              bgcolor: '#121216',
              border: '1px dashed #2A2A33',
              textAlign: 'center',
            }}
          >
            <Typography sx={{ fontSize: 12, color: colors.muted, fontWeight: 600 }}>
              Ожидание игрока…
            </Typography>
          </Box>
        ))}
      </Stack>
    </Box>
  );
}

export default function RankedMatchPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user, refreshUser } = useAuth();

  const roomId = id && !isNaN(Number(id)) ? Number(id) : null;
  const [room, setRoom] = useState<RoomResponse | null>(null);
  const [connectCmd, setConnectCmd] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(Boolean(roomId));
  const [error, setError] = useState<string | null>(roomId ? null : 'Не указан корректный ID рейтингового матча.');
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    if (!roomId) return;

    let isMounted = true;

    const loadData = async () => {
      try {
        const roomData = await fetchRoom(roomId);
        if (!isMounted) return;

        // Если это кастомная комната, переводим на классическую страницу кастомного матча
        if (roomData.is_ranked === false) {
          navigate(paths.match(roomData.id), { replace: true });
          return;
        }

        setRoom(roomData);
        setError(null);

        if (roomData.connect) {
          setConnectCmd(roomData.connect);
        } else {
          try {
            const connectData = await fetchConnectCommand(roomId);
            if (isMounted && connectData?.connect) {
              setConnectCmd(connectData.connect);
            }
          } catch {
            // Сервер может ещё настраиваться
          }
        }

        if (roomData.status === 'finished' && user?.current_room_id === roomData.id) {
          void refreshUser();
        }
      } catch {
        if (isMounted) {
          setError(`Рейтинговый матч #${roomId} не найден.`);
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    void loadData();
    const interval = window.setInterval(() => {
      void loadData();
    }, 3000);

    return () => {
      isMounted = false;
      window.clearInterval(interval);
    };
  }, [roomId, navigate, refreshUser, user?.current_room_id]);

  const copy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setToast(`${label} скопирован в буфер обмена`);
    } catch {
      setToast('Не удалось скопировать');
    }
  };

  const { teamAPlayers, teamBPlayers } = useMemo(() => {
    if (!room) return { teamAPlayers: [] as RoomPlayer[], teamBPlayers: [] as RoomPlayer[] };

    const explicitA = room.players.filter((p) => p.team === 'A');
    const explicitB = room.players.filter((p) => p.team === 'B');
    if (explicitA.length > 0 || explicitB.length > 0) {
      return { teamAPlayers: explicitA, teamBPlayers: explicitB };
    }

    const half = Math.ceil(room.players.length / 2);
    return {
      teamAPlayers: room.players.slice(0, half),
      teamBPlayers: room.players.slice(half),
    };
  }, [room]);

  if (loading) {
    return (
      <Box sx={{ py: 12, textAlign: 'center' }}>
        <CircularProgress sx={{ color: colors.primary }} />
        <Typography sx={{ mt: 2, color: 'text.secondary', fontSize: 14 }}>
          Загрузка рейтингового матча #{roomId}…
        </Typography>
      </Box>
    );
  }

  if (error || !room) {
    return (
      <Box sx={{ py: 6, maxWidth: 600, mx: 'auto' }}>
        <Alert severity="error" sx={{ mb: 3 }}>
          {error ?? 'Матч не найден на сервере.'}
        </Alert>
        <Button variant="contained" component={RouterLink} to={paths.matchmaking}>
          Вернуться в матчмейкинг
        </Button>
      </Box>
    );
  }

  const modeMeta = MODE_INFO[room.game_mode.toLowerCase()] ?? {
    short: room.game_mode,
    label: room.game_mode,
    teamSize: Math.max(1, Math.ceil(room.players.length / 2)),
  };
  const statusMeta = getStatusMeta(room.status);
  const mapInfo = MAP_POOL.find((m) => m.code.toLowerCase() === room.map_name.toLowerCase());
  const mapDisplayName = mapInfo?.name ?? room.map_name;
  const mapAccent = mapInfo?.accent ?? colors.primary;
  const mapBadge = mapInfo?.badge ?? room.map_name.slice(0, 3).toUpperCase();

  const resolvedConnect = room.connect || connectCmd;
  const serverIp =
    room.server?.ip
      ? `${room.server.ip}:${room.server.port}`
      : resolvedConnect.replace(/^connect\s+/i, '').trim();
  const steamLink = room.steam_link || (serverIp ? `steam://connect/${serverIp}` : '');
  const isFinished = room.status.toLowerCase() === 'finished';
  const hasServer = Boolean(serverIp) && !isFinished;

  const avgEloA = getAverageElo(teamAPlayers);
  const avgEloB = getAverageElo(teamBPlayers);

  return (
    <Box sx={{ maxWidth: 1180, mx: 'auto', display: 'flex', flexDirection: 'column', gap: 3, pb: 4 }}>
      {/* Top FACEIT-style Match Banner */}
      <Box
        sx={{
          bgcolor: colors.panel,
          border: 1,
          borderColor: colors.border,
          borderRadius: 2.5,
          p: { xs: 2.5, md: 3 },
          boxShadow: '0 8px 32px rgba(0, 0, 0, 0.45)',
          backgroundImage:
            'radial-gradient(circle at 50% 0%, rgba(255, 85, 0, 0.14) 0%, rgba(24, 24, 27, 0) 65%)',
        }}
      >
        <Box
          sx={{
            display: 'grid',
            gridTemplateColumns: { xs: '1fr', md: '1fr auto 1fr' },
            alignItems: 'center',
            gap: { xs: 2, md: 3 },
          }}
        >
          {/* Left team summary */}
          <Box sx={{ textAlign: { xs: 'center', md: 'left' } }}>
            <Typography
              sx={{
                fontSize: { xs: 18, md: 22 },
                fontWeight: 900,
                color: '#FFFFFF',
                letterSpacing: '0.04em',
                textTransform: 'uppercase',
              }}
            >
              Команда A
            </Typography>
            <Typography variant="caption" sx={{ color: colors.textSecondary, fontSize: 12, fontWeight: 600 }}>
              {teamAPlayers.length > 0 ? `Средний рейтинг: ${fmt.format(avgEloA)} ELO` : 'Состав формируется'}
            </Typography>
          </Box>

          {/* Center match status & mode */}
          <Box sx={{ textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1 }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
              <EmojiEvents sx={{ fontSize: 15, color: colors.primary }} />
              <Typography
                sx={{
                  fontSize: 11,
                  fontWeight: 800,
                  color: colors.textSecondary,
                  textTransform: 'uppercase',
                  letterSpacing: '0.1em',
                }}
              >
                Рейтинговый матч · {modeMeta.short} · #{room.id}
              </Typography>
            </Stack>

            <Box
              sx={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 1,
                px: 2,
                py: 0.6,
                borderRadius: '999px',
                bgcolor: statusMeta.bg,
                border: `1px solid ${statusMeta.border}`,
              }}
            >
              <Box
                sx={{
                  width: 8,
                  height: 8,
                  borderRadius: '50%',
                  bgcolor: statusMeta.color,
                  boxShadow: `0 0 10px ${statusMeta.color}`,
                }}
              />
              <Typography
                sx={{
                  fontSize: 12,
                  fontWeight: 900,
                  color: statusMeta.color,
                  letterSpacing: '0.08em',
                }}
              >
                {statusMeta.label}
              </Typography>
            </Box>

            <Typography variant="caption" sx={{ color: colors.muted, fontSize: 11 }}>
              Counter-Strike: Source · {mapDisplayName}
            </Typography>
          </Box>

          {/* Right team summary */}
          <Box sx={{ textAlign: { xs: 'center', md: 'right' } }}>
            <Typography
              sx={{
                fontSize: { xs: 18, md: 22 },
                fontWeight: 900,
                color: '#FFFFFF',
                letterSpacing: '0.04em',
                textTransform: 'uppercase',
              }}
            >
              Команда B
            </Typography>
            <Typography variant="caption" sx={{ color: colors.textSecondary, fontSize: 12, fontWeight: 600 }}>
              {teamBPlayers.length > 0 ? `Средний рейтинг: ${fmt.format(avgEloB)} ELO` : 'Состав формируется'}
            </Typography>
          </Box>
        </Box>
      </Box>

      {/* Main 3-Column FACEIT Layout */}
      <Box
        sx={{
          display: 'grid',
          gap: 3,
          gridTemplateColumns: {
            xs: '1fr',
            lg: 'minmax(260px, 1fr) minmax(320px, 380px) minmax(260px, 1fr)',
          },
          alignItems: 'start',
        }}
      >
        {/* Left: Team A */}
        <TeamColumn
          title="Команда A"
          accentColor="#3B82F6"
          players={teamAPlayers}
          teamSize={modeMeta.teamSize}
          currentUserId={user?.id}
        />

        {/* Center: Map + Server Connect + Info */}
        <Stack spacing={2.5}>
          {/* Map card */}
          <Box
            sx={{
              bgcolor: colors.panel,
              border: 1,
              borderColor: colors.border,
              borderRadius: 2,
              overflow: 'hidden',
              boxShadow: '0 6px 24px rgba(0, 0, 0, 0.35)',
            }}
          >
            <Box
              sx={{
                p: 2.5,
                display: 'flex',
                alignItems: 'center',
                gap: 2,
                backgroundImage: `linear-gradient(135deg, ${mapAccent}29 0%, rgba(24, 24, 27, 0.95) 75%)`,
                borderBottom: 1,
                borderColor: colors.border,
              }}
            >
              <Box
                sx={{
                  width: 56,
                  height: 56,
                  borderRadius: 1.5,
                  bgcolor: mapAccent,
                  color: '#FFFFFF',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 18,
                  fontWeight: 900,
                  letterSpacing: '0.04em',
                  flexShrink: 0,
                  boxShadow: `0 6px 20px ${mapAccent}66`,
                }}
              >
                {mapBadge}
              </Box>
              <Box sx={{ minWidth: 0 }}>
                <Typography
                  sx={{
                    fontSize: 10,
                    fontWeight: 800,
                    color: colors.textSecondary,
                    textTransform: 'uppercase',
                    letterSpacing: '0.1em',
                  }}
                >
                  Карта матча
                </Typography>
                <Typography sx={{ fontSize: 22, fontWeight: 900, color: '#FFFFFF', lineHeight: 1.2 }}>
                  {mapDisplayName}
                </Typography>
                <Typography variant="caption" sx={{ color: colors.textSecondary, fontFamily: 'ui-monospace, "SF Mono", Menlo, Consolas, monospace' }}>
                  {room.map_name}.bsp
                </Typography>
              </Box>
            </Box>

            {/* Server connection block */}
            <Box sx={{ p: 2.5 }}>
              {isFinished ? (
                <Box sx={{ textAlign: 'center', py: 1 }}>
                  <Typography sx={{ fontSize: 14, fontWeight: 700, color: '#FFFFFF', mb: 0.75 }}>
                    Матч завершён
                  </Typography>
                  <Typography variant="caption" sx={{ color: colors.textSecondary, display: 'block', mb: 2 }}>
                    Сервер освобождён, результаты рейтинга обновлены.
                  </Typography>
                  <Button
                    variant="contained"
                    fullWidth
                    component={RouterLink}
                    to={paths.matchmaking}
                    sx={{ minHeight: 44, fontWeight: 800 }}
                  >
                    Вернуться в матчмейкинг
                  </Button>
                </Box>
              ) : hasServer ? (
                <Stack spacing={1.5}>
                  <Button
                    variant="contained"
                    size="large"
                    fullWidth
                    startIcon={<OpenInNew />}
                    href={steamLink}
                    sx={{
                      minHeight: 50,
                      fontSize: 15,
                      fontWeight: 900,
                      letterSpacing: '0.05em',
                      textTransform: 'uppercase',
                      boxShadow: '0 6px 22px rgba(255, 85, 0, 0.42)',
                      '&:hover': {
                        boxShadow: '0 8px 26px rgba(255, 85, 0, 0.55)',
                      },
                    }}
                  >
                    Подключиться к серверу
                  </Button>

                  <Box
                    sx={{
                      px: 1.5,
                      py: 0.9,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 1,
                      bgcolor: colors.page,
                      border: 1,
                      borderColor: colors.border,
                      borderRadius: 1,
                    }}
                  >
                    <Typography
                      sx={{
                        fontFamily: 'ui-monospace, "SF Mono", Menlo, Consolas, monospace',
                        fontSize: 12,
                        color: '#E4E4E7',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {resolvedConnect || `connect ${serverIp}`}
                    </Typography>
                    <IconButton
                      size="small"
                      aria-label="Скопировать команду подключения"
                      onClick={() => copy(resolvedConnect || `connect ${serverIp}`, 'Команда подключения')}
                      sx={{ color: colors.textSecondary, '&:hover': { color: '#FFFFFF' } }}
                    >
                      <ContentCopy sx={{ fontSize: 15 }} />
                    </IconButton>
                  </Box>

                  <Button
                    variant="outlined"
                    size="small"
                    fullWidth
                    startIcon={<ContentCopy fontSize="small" />}
                    onClick={() => copy(serverIp, 'IP сервера')}
                    sx={{ fontWeight: 700, fontSize: 12 }}
                  >
                    Скопировать IP ({serverIp})
                  </Button>

                  <Typography variant="caption" sx={{ color: colors.muted, textAlign: 'center', fontSize: 11, lineHeight: 1.4 }}>
                    Нажмите «Подключиться к серверу» или вставьте команду в консоль CS:S (клавиша ~).
                  </Typography>
                </Stack>
              ) : (
                <Box sx={{ textAlign: 'center', py: 2 }}>
                  <CircularProgress size={26} sx={{ color: colors.primary, mb: 1.5 }} />
                  <Typography sx={{ fontSize: 13, fontWeight: 700, color: '#FFFFFF' }}>
                    Подготовка игрового сервера…
                  </Typography>
                  <Typography variant="caption" sx={{ color: colors.textSecondary, display: 'block', mt: 0.5 }}>
                    Адрес подключения появится автоматически, как только сервер будет готов.
                  </Typography>
                </Box>
              )}
            </Box>
          </Box>

          {/* Read-only match metadata */}
          <Box
            sx={{
              bgcolor: colors.panel,
              border: 1,
              borderColor: colors.border,
              borderRadius: 2,
              overflow: 'hidden',
              boxShadow: '0 6px 24px rgba(0, 0, 0, 0.35)',
            }}
          >
            <Box
              sx={{
                px: 2,
                py: 1.25,
                borderBottom: 1,
                borderColor: colors.border,
                display: 'flex',
                alignItems: 'center',
                gap: 1,
              }}
            >
              <SportsEsportsOutlined sx={{ fontSize: 16, color: colors.primary }} />
              <Typography sx={{ fontSize: 12, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.06em', color: colors.textSecondary }}>
                Информация о матче
              </Typography>
            </Box>

            <KeyValueList
              items={[
                { label: 'Игра', value: 'Counter-Strike: Source' },
                { label: 'Тип матча', value: 'Рейтинговый' },
                { label: 'Формат', value: modeMeta.label },
                { label: 'Карта', value: `${mapDisplayName} (${room.map_name})` },
                ...(room.server
                  ? [
                      {
                        label: 'Сервер',
                        value: (
                          <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center', justifyContent: 'flex-end' }}>
                            {room.server.region && <PublicOutlined sx={{ fontSize: 14, color: colors.textSecondary }} />}
                            <span>
                              {room.server.name}
                              {room.server.region ? ` · ${room.server.region.toUpperCase()}` : ''}
                            </span>
                          </Stack>
                        ),
                      },
                    ]
                  : []),
              ]}
            />
          </Box>
        </Stack>

        {/* Right: Team B */}
        <TeamColumn
          title="Команда B"
          accentColor="#F59E0B"
          players={teamBPlayers}
          teamSize={modeMeta.teamSize}
          currentUserId={user?.id}
        />
      </Box>

      <Snackbar
        open={toast !== null}
        autoHideDuration={2500}
        onClose={() => setToast(null)}
        message={toast}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      />
    </Box>
  );
}
