import Close from '@mui/icons-material/Close';
import HourglassTop from '@mui/icons-material/HourglassTop';
import PersonAddAlt from '@mui/icons-material/PersonAddAltOutlined';
import Box from '@mui/material/Box';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import PlayerAvatar from '@/components/PlayerAvatar';
import { colors } from '@/theme';
import type { Player } from '@/types';
import { fmt } from '@/utils/format';

export interface PendingInviteSlot {
  inviteId: number;
  player: Player;
}

export interface TeammateSlot {
  userId?: number;
  player?: Player;
  isCurrentUser?: boolean;
  pendingInvite?: PendingInviteSlot;
}

interface TeammateCardProps {
  slotIndex: number;
  slot: TeammateSlot;
  onInvite: () => void;
  onRemove: () => void;
  onCancelInvite?: () => void;
  canInvite?: boolean;
  canRemove?: boolean;
  label?: string;
}

export default function TeammateCard({
  slotIndex: _idx,
  slot,
  onInvite,
  onRemove,
  onCancelInvite,
  canInvite = true,
  canRemove = true,
  label,
}: TeammateCardProps) {
  if (slot.player) {
    const { player, isCurrentUser } = slot;
    return (
      <Box
        sx={{
          position: 'relative',
          bgcolor: isCurrentUser ? '#19191E' : colors.panel,
          border: isCurrentUser ? `2px solid ${colors.primary}` : 1,
          borderColor: isCurrentUser ? colors.primary : colors.border,
          borderRadius: 2,
          p: 2.5,
          minHeight: 270,
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          textAlign: 'center',
          boxShadow: isCurrentUser
            ? '0 6px 24px rgba(255, 85, 0, 0.2)'
            : '0 4px 16px rgba(0, 0, 0, 0.35)',
          transition: 'all 0.15s ease',
          '&:hover': {
            borderColor: isCurrentUser ? colors.primary : '#3F3F46',
          },
        }}
      >
        {(label || isCurrentUser) && (
          <Box
            sx={{
              position: 'absolute',
              top: 10,
              left: 12,
              px: 1,
              py: 0.2,
              borderRadius: '4px',
              bgcolor: isCurrentUser ? 'rgba(255, 85, 0, 0.2)' : 'rgba(255, 255, 255, 0.06)',
              fontSize: 10,
              fontWeight: 800,
              color: isCurrentUser ? colors.primary : colors.textSecondary,
              textTransform: 'uppercase',
              letterSpacing: '0.04em',
            }}
          >
            {isCurrentUser ? 'ВЫ' : label}
          </Box>
        )}

        {canRemove && !isCurrentUser && (
          <Tooltip title="Исключить из лобби" arrow>
            <IconButton
              size="small"
              onClick={onRemove}
              sx={{
                position: 'absolute',
                top: 8,
                right: 8,
                color: colors.textSecondary,
                '&:hover': { color: colors.danger },
              }}
            >
              <Close fontSize="small" />
            </IconButton>
          </Tooltip>
        )}

        <Box sx={{ position: 'relative', display: 'inline-flex', mb: 1.5 }}>
          <PlayerAvatar
            initials={player.initials}
            size={64}
            sx={{
              border: `2px solid ${player.level === 10 ? '#EF4444' : colors.primary}`,
              borderRadius: '50%',
              fontSize: 20,
            }}
          />
          <Box
            sx={{
              position: 'absolute',
              bottom: -6,
              left: '50%',
              transform: 'translateX(-50%)',
              px: 0.7,
              py: 0.1,
              bgcolor: player.level === 10 ? '#EF4444' : colors.primary,
              color: '#FFFFFF',
              fontSize: 9,
              fontWeight: 900,
              borderRadius: '999px',
              border: '2px solid #18181B',
              lineHeight: 1.1,
            }}
          >
            LVL {player.level}
          </Box>
        </Box>

        <Typography
          sx={{
            fontSize: 15,
            fontWeight: 800,
            color: '#FFFFFF',
            mb: 0.5,
            maxWidth: 140,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {player.name}
        </Typography>
        <Typography variant="caption" sx={{ color: colors.textSecondary, mb: 1.5, fontSize: 11 }}>
          {player.countryCode} · {player.country}
        </Typography>

        <Box
          sx={{
            bgcolor: 'rgba(255, 255, 255, 0.05)',
            border: '1px solid rgba(255, 255, 255, 0.1)',
            px: 1.25,
            py: 0.3,
            borderRadius: '4px',
          }}
        >
          <Typography sx={{ fontSize: 12, fontWeight: 700, color: colors.textSecondary }}>
            {fmt.format(player.elo)} ELO
          </Typography>
        </Box>
      </Box>
    );
  }

  if (slot.pendingInvite) {
    const { player } = slot.pendingInvite;
    return (
      <Box
        sx={{
          position: 'relative',
          bgcolor: '#15151A',
          border: '1.5px dashed rgba(255, 85, 0, 0.55)',
          borderRadius: 2,
          p: 2.5,
          minHeight: 270,
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          textAlign: 'center',
          boxShadow: '0 4px 16px rgba(0, 0, 0, 0.28)',
        }}
      >
        {canRemove && onCancelInvite && (
          <Tooltip title="Отменить приглашение" arrow>
            <IconButton
              size="small"
              onClick={onCancelInvite}
              sx={{
                position: 'absolute',
                top: 8,
                right: 8,
                color: colors.textSecondary,
                '&:hover': { color: colors.danger },
              }}
            >
              <Close fontSize="small" />
            </IconButton>
          </Tooltip>
        )}

        <Box sx={{ position: 'relative', display: 'inline-flex', mb: 1.5, opacity: 0.72 }}>
          <PlayerAvatar
            initials={player.initials}
            size={64}
            sx={{
              border: '2px dashed rgba(255, 85, 0, 0.65)',
              borderRadius: '50%',
              fontSize: 20,
            }}
          />
          <Box
            sx={{
              position: 'absolute',
              bottom: -6,
              left: '50%',
              transform: 'translateX(-50%)',
              px: 0.7,
              py: 0.1,
              bgcolor: '#2A2A33',
              color: '#FFFFFF',
              fontSize: 9,
              fontWeight: 900,
              borderRadius: '999px',
              border: '2px solid #15151A',
              lineHeight: 1.1,
            }}
          >
            LVL {player.level}
          </Box>
        </Box>

        <Typography
          sx={{
            fontSize: 15,
            fontWeight: 800,
            color: '#E4E4E7',
            mb: 0.5,
            maxWidth: 140,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {player.name}
        </Typography>

        <Typography variant="caption" sx={{ color: colors.muted, mb: 1.5, fontSize: 11 }}>
          {fmt.format(player.elo)} ELO
        </Typography>

        <Box
          sx={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 0.6,
            bgcolor: 'rgba(255, 85, 0, 0.12)',
            border: '1px solid rgba(255, 85, 0, 0.35)',
            color: colors.primary,
            px: 1.25,
            py: 0.35,
            borderRadius: '999px',
            fontSize: 11,
            fontWeight: 700,
          }}
        >
          <HourglassTop sx={{ fontSize: 13 }} />
          <span>Ожидание ответа…</span>
        </Box>
      </Box>
    );
  }

  return (
    <Box
      onClick={canInvite ? onInvite : undefined}
      sx={{
        bgcolor: '#131317',
        border: '1.5px dashed #2A2A33',
        borderRadius: 2,
        p: 2.5,
        minHeight: 270,
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        textAlign: 'center',
        cursor: canInvite ? 'pointer' : 'default',
        opacity: canInvite ? 1 : 0.65,
        transition: 'all 0.15s ease',
        ...(canInvite && {
          '&:hover': {
            borderColor: colors.primary,
            bgcolor: 'rgba(255, 85, 0, 0.04)',
            transform: 'translateY(-2px)',
            '& .plus-circle': {
              bgcolor: colors.primary,
              color: '#FFFFFF',
              transform: 'scale(1.08)',
            },
          },
        }),
      }}
    >
      <Box
        className="plus-circle"
        sx={{
          width: 52,
          height: 52,
          borderRadius: '50%',
          bgcolor: '#1C1C22',
          border: '1px solid #32323D',
          color: colors.textSecondary,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          mb: 1.5,
          transition: 'all 0.15s ease',
        }}
      >
        <PersonAddAlt sx={{ fontSize: 24 }} />
      </Box>

      <Typography sx={{ fontSize: 13, fontWeight: 700, color: colors.textSecondary, mb: 0.5 }}>
        {label ? 'Слот напарника' : 'Свободный слот'}
      </Typography>
      <Typography variant="caption" sx={{ color: colors.muted, fontSize: 11 }}>
        {canInvite ? 'Нажмите, чтобы позвать' : 'Приглашать может капитан'}
      </Typography>
    </Box>
  );
}
