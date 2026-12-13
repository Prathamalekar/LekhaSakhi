// First-run Setup (section 5): clean, warm, no gradients, factual trust explanation.
import { CheckCircle2, Mic, Sparkles, Users } from 'lucide-react'
import { useState } from 'react'
import { AppShell } from '../../components/AppShell'
import { Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'
import type { GroupIn } from '../../store/types'
import { t as tt } from '../../i18n'

export function Setup({ busy, error, onCreate, onDemo }: {
  busy: boolean
  error: string | null
  onCreate: (group: GroupIn) => void
  onDemo: () => void
}) {
  const [name, setName] = useState('')
  const [savings, setSavings] = useState('100')
  const [rate, setRate] = useState('1')
  const [frequency, setFrequency] = useState<GroupIn['meeting_frequency']>('monthly')
  const [fund, setFund] = useState('0')
  const valid =
    name.trim() &&
    /^\d+$/.test(savings) &&
    /^\d+$/.test(rate) &&
    Number(rate) <= 10 &&
    /^\d+$/.test(fund)

  return (
    <AppShell>
      <section className="grid grid-cols-1 items-start gap-8 py-4 lg:grid-cols-2">
        <div className="animate-fade-up space-y-5">
          <span className="inline-flex items-center gap-2 rounded-full bg-sage px-3.5 py-1 text-[0.9375rem] font-semibold text-primary-deep">
            <Sparkles className="size-4" aria-hidden /> {tt('Lekha Sakhi ·')} <span lang="hi">लेखा सखी</span>
          </span>
          <h1 className="text-[2rem] font-bold leading-tight tracking-tight text-ink sm:text-[2.5rem]">
            {tt('Samooh ka hisaab,')} <span className="text-primary">{tt('awaaz se.')}</span>
          </h1>
          <p className="text-[1.125rem] leading-relaxed text-ink-soft">
            {tt('Har didi apni rakam bolti hai. App padh kar sunati hai. “Haan” ke baad hi likha jaata hai.')}
          </p>
          <ul className="space-y-3 text-[1rem] text-ink">
            <li className="flex items-center gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
                <Mic className="size-5" aria-hidden />
              </span>
              <span>{tt('Hindi aur Hinglish mein boliye')}</span>
            </li>
            <li className="flex items-center gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
                <CheckCircle2 className="size-5" aria-hidden />
              </span>
              <span>{tt('Har rakam padh kar sunayi jaati hai; “haan” ke bina kuch darj nahi hota')}</span>
            </li>
            <li className="flex items-center gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-sage text-primary">
                <Users className="size-5" aria-hidden />
              </span>
              <span>{tt('Meeting ke ant mein nakad ka milaan aur teenon padadhikari ki muhar')}</span>
            </li>
          </ul>
        </div>

        <Card className="animate-pop space-y-4 p-6 sm:p-7">
          <h2 className="text-[1.375rem] font-semibold text-ink">{tt('Apna samooh banaiye')}</h2>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              if (valid) {
                onCreate({
                  name: name.trim(),
                  savings_per_meeting: Number(savings),
                  interest_rate_percent_per_month: Number(rate),
                  meeting_frequency: frequency,
                  opening_earnings: Number(fund),
                })
              }
            }}
          >
            <Field label={tt('Samooh ka naam')}>
              <input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder={tt('Jaise: Lakshmi Mahila SHG')} className={inputClass} />
            </Field>
            <div className="grid grid-cols-1 items-end gap-3.5 sm:grid-cols-2">
              <Field label={tt('Har meeting ki bachat (₹)')}>
                <input inputMode="numeric" value={savings} onChange={(e) => setSavings(e.target.value)} className={`${inputClass} tabular-nums`} />
              </Field>
              <Field label={tt('Byaaj (% har mahina)')}>
                <input inputMode="numeric" value={rate} onChange={(e) => setRate(e.target.value)} className={`${inputClass} tabular-nums`} />
              </Field>
            </div>
            <Field
              label={tt('Pehle ki kamaai: byaaj + jurmana (₹)')}
              hint={tt('Khaata apne aap ginta hai: kul bachat + kamaai − baaki loan. Naya samooh ho to 0 rakhiye.')}
            >
              <input inputMode="numeric" value={fund} onChange={(e) => setFund(e.target.value)} className={`${inputClass} tabular-nums`} />
            </Field>
            <Field label={tt('Meeting kab hoti hai')}>
              <select value={frequency} onChange={(e) => setFrequency(e.target.value as GroupIn['meeting_frequency'])} className={inputClass}>
                <option value="weekly">{tt('Har hafte')}</option>
                <option value="fortnightly">{tt('Har 15 din')}</option>
                <option value="monthly">{tt('Har mahine')}</option>
              </select>
            </Field>
            <ErrorNote>{error}</ErrorNote>
            <Button type="submit" className="w-full min-h-[3.5rem] text-[1.125rem]" disabled={!valid || busy}>
              {tt('Samooh banaiye →')}
            </Button>
          </form>
          <div className="flex items-center gap-3 text-[0.9375rem] text-ink-soft">
            <span className="h-px flex-1 bg-line" /> {tt('ya')} <span className="h-px flex-1 bg-line" />
          </div>
          <Button kind="secondary" icon={Sparkles} className="w-full" disabled={busy} onClick={onDemo}>
            {tt('Demo samooh se try karein (10 didi)')}
          </Button>
        </Card>
      </section>
    </AppShell>
  )
}
