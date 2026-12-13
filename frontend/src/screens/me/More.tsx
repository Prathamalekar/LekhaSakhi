// Her More tab (section 5): profile row, Language & voice, Privacy, Schemes, Approvals (office bearers),
// Gram sangathan (VO/CLF), and Madad: help aloud, Seekhiye (lessons), Naya kya hai, and Sandesh.
import {
  ChevronRight,
  CircleCheck,
  CircleHelp,
  Flag,
  GraduationCap,
  Landmark,
  MessageSquare,
  Network,
  PiggyBank,
  QrCode,
  Settings2,
  ShieldCheck,
  Sparkles,
  UsersRound,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import { Avatar } from '../../components/Avatar'
import { PhoneFrame } from '../../components/PhoneFrame'
import { Badge, Card } from '../../components/ui'
import { seenVersion } from '../../store/help'
import { canScanQr } from '../../store/offlineApproval'
import type { Me } from '../../store/types'
import { say } from '../../voice/readback'
import { askSakhi } from '../../voice/sakhiBus'
import type { Speaker } from '../../voice/types'
import type { MeScreen } from './Khata'
import { t as tt } from '../../i18n'

const ROLE_NAME: Record<string, string> = {
  president: 'Adhyaksh',
  secretary: 'Sachiv',
  treasurer: 'Koshadhyaksh',
  bookkeeper: 'Bookkeeper',
  crp: 'CRP',
  member: 'Sadasya',
}

const OFFICE_BEARER_ROLES = new Set(['president', 'secretary', 'treasurer', 'crp'])

export function More({ me, speaker, onGo, onManage }: {
  me: Me
  speaker: Speaker
  onGo: (to: MeScreen) => void
  onManage?: () => void
}) {
  const isOfficer = me.roles.some((r) => OFFICE_BEARER_ROLES.has(r))
  const hasFederation = Boolean(me.federations?.length)
  const helpLine = say('route_to_help')

  return (
    <PhoneFrame
      title={tt('Aur suvidhaayein')}
      who={me.name}
      online={null}
      speaker={speaker}
      help={helpLine}
      sayOnOpen={false}
      onMic={() => askSakhi(true)}
    >
      {/* Profile row */}
      <Card className="flex items-center gap-3.5">
        <Avatar name={me.name} size="lg" />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-[1.25rem] font-semibold text-ink">{me.name}</h2>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {me.roles.length > 0 ? (
              me.roles.map((r) => (
                <Badge key={r} tone="primary">{ROLE_NAME[r] ?? r}</Badge>
              ))
            ) : (
              <Badge tone="stone">{tt('Sadasya')}</Badge>
            )}
          </div>
        </div>
      </Card>

      {/* Main settings & features */}
      <section className="space-y-2.5">
        <h3 className="text-[0.9375rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Settings aur sevaayein')}</h3>
        <div className="space-y-2">
          <MenuRow
            icon={Settings2}
            title={tt('Bhasha aur awaaz')}
            subtitle={tt('Bhasha, awaaz ki raftaar, akshar ka aakaar, offline pack')}
            onClick={() => onGo('settings')}
          />
          <MenuRow
            icon={ShieldCheck}
            title={tt('Meri jaankaari (Privacy)')}
            subtitle={tt('Aapki sahmati aur jaankaari par poora adhikar')}
            onClick={() => onGo('privacy')}
          />
          {me.member_id && (
            <MenuRow
              icon={Landmark}
              title={tt('Meri yojanaayein')}
              subtitle={tt('Sarkari bima, pension aur bachat yojanaayein')}
              onClick={() => onGo('schemes')}
            />
          )}
          {me.member_id && (
            <MenuRow
              icon={PiggyBank}
              title={tt('Mere lakshya')}
              subtitle={tt('Bachat ke gullak aur har baithak ka hisaab')}
              onClick={() => onGo('goals')}
            />
          )}
          {me.member_id && (
            <MenuRow
              icon={Wallet}
              title={tt('Meri kamaai diary')}
              subtitle={tt('Aapki kamaai aur kharch ka niji record')}
              onClick={() => onGo('income')}
            />
          )}
        </div>
      </section>

      {/* Officer / VO / Group management */}
      {(isOfficer || hasFederation || onManage || canScanQr()) && (
        <section className="space-y-2.5">
          <h3 className="text-[0.9375rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Padadhikari aur samooh')}</h3>
          <div className="space-y-2">
            {isOfficer && (
              <MenuRow
                icon={CircleCheck}
                title={tt('Manzoori')}
                subtitle={tt('Prastaav suniye aur apna angootha lagaiye')}
                onClick={() => onGo('approvals')}
              />
            )}
            {canScanQr() && (
              <MenuRow
                icon={QrCode}
                title={tt('QR se manzoori')}
                subtitle={tt('Bina internet samooh ke phone ka QR scan karein')}
                onClick={() => onGo('scan')}
              />
            )}
            {onManage && (
              <MenuRow
                icon={UsersRound}
                title={tt('Samooh sambhaliye')}
                subtitle={tt('Baithak, sadasya aur samooh ki bahi')}
                onClick={onManage}
              />
            )}
            {hasFederation && (
              <MenuRow
                icon={Network}
                title={tt('Gram sangathan (VO / CLF)')}
                subtitle={tt('Samoohon ka haal, muhar aur CIF')}
                onClick={() => onGo('federation')}
              />
            )}
          </div>
        </section>
      )}

      {/* Help */}
      <section className="space-y-2.5">
        <h3 className="text-[0.9375rem] font-semibold uppercase tracking-wide text-ink-soft">{tt('Madad')}</h3>
        <MenuRow
          icon={CircleHelp}
          title={tt('Madad suniye')}
          subtitle={tt('App kaise chalayein, awaaz mein suniye')}
          onClick={() => { speaker.cancel(); void speaker.speak(helpLine) }}
        />
        <MenuRow
          icon={GraduationCap}
          title={tt('Seekhiye')}
          subtitle={tt('Haan, byaaj, manzoori, QR, muhar: chhote paath awaaz mein')}
          onClick={() => onGo('learn')}
        />
        <MenuRow
          icon={Sparkles}
          title={seenVersion() ? tt('Naya kya hai') : tt('Naya kya hai (nayi baat)')}
          subtitle={tt('Is update mein kya badla')}
          onClick={() => onGo('whats_new')}
        />
        <MenuRow
          icon={Flag}
          title={tt('Meri shikayatein')}
          subtitle={tt('Hisaab mein kuch galat lage to bataiye; samooh baithak mein suljhata hai')}
          onClick={() => onGo('disputes')}
        />
        <MenuRow
          icon={MessageSquare}
          title={tt('Sandesh')}
          subtitle={tt('Raseed aur yaad: likha hua ya awaaz mein, kis samay')}
          onClick={() => onGo('messages')}
        />
      </section>
    </PhoneFrame>
  )
}

function MenuRow({
  icon: Icon,
  title,
  subtitle,
  onClick,
}: {
  icon: LucideIcon
  title: string
  subtitle: string
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-[4rem] w-full items-center gap-3.5 rounded-2xl border border-line bg-surface px-4 py-3 text-left shadow-[var(--shadow-card)] transition duration-150 hover:border-primary/40 hover:bg-sage/25 active:scale-[0.99]"
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
        <Icon className="size-5" aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[1rem] font-semibold text-ink leading-snug">{tt(title)}</span>
        <span className="block text-[0.875rem] text-ink-soft leading-snug">{tt(subtitle)}</span>
      </span>
      <ChevronRight className="size-5 shrink-0 text-ink-soft/70" aria-hidden />
    </button>
  )
}
