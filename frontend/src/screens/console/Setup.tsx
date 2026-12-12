import { Mic, ShieldCheck, Sparkles, Users } from 'lucide-react'
import { useState } from 'react'
import type { GroupIn } from '../../store/types'
import { AppShell } from '../../components/AppShell'
import { Button, Card, ErrorNote, Field, inputClass } from '../../components/ui'

/** First run: the app starts empty. Create your own group, or look around with the demo group. */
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
  const valid = name.trim() && /^\d+$/.test(savings) && /^\d+$/.test(rate) && Number(rate) <= 10 && /^\d+$/.test(fund)

  return (
    <AppShell>
      <section className="grid items-center gap-8 py-4 lg:grid-cols-2">
        <div className="animate-fade-up space-y-5">
          <span className="inline-flex items-center gap-2 rounded-full bg-emerald-100 px-3 py-1 text-sm font-semibold text-emerald-800">
            <Sparkles className="size-4" aria-hidden /> Lekha Sakhi · लेखा सखी
          </span>
          <h1 className="text-4xl font-black leading-tight tracking-tight text-stone-900 sm:text-5xl">
            Samooh ka hisaab, <span className="bg-gradient-to-r from-emerald-600 to-amber-500 bg-clip-text text-transparent">awaaz se.</span>
          </h1>
          <p className="text-xl text-stone-600">
            Har didi apni rakam bolti hai. App padh kar sunati hai. "Haan" ke baad hi likha jaata hai.
          </p>
          <ul className="space-y-3 text-lg text-stone-700">
            <li className="flex items-center gap-3"><Mic className="size-6 text-emerald-600" aria-hidden /> Hindi aur Hinglish mein boliye</li>
            <li className="flex items-center gap-3"><ShieldCheck className="size-6 text-emerald-600" aria-hidden /> Paisa hamesha hamara apna code ginta hai, AI nahi</li>
            <li className="flex items-center gap-3"><Users className="size-6 text-emerald-600" aria-hidden /> Meeting ke ant mein nakad ka milaan</li>
          </ul>
        </div>

        <Card className="animate-pop space-y-4 p-6 sm:p-8">
          <h2 className="text-2xl font-bold">Apna samooh banaiye</h2>
          <form className="space-y-4" onSubmit={(e) => {
            e.preventDefault()
            if (valid) onCreate({ name: name.trim(), savings_per_meeting: Number(savings), interest_rate_percent_per_month: Number(rate), meeting_frequency: frequency, opening_earnings: Number(fund) })
          }}>
            <Field label="Samooh ka naam">
              <input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Jaise: Lakshmi Mahila SHG" className={inputClass} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Har meeting ki bachat (₹)">
                <input inputMode="numeric" value={savings} onChange={(e) => setSavings(e.target.value)} className={`${inputClass} tabular-nums`} />
              </Field>
              <Field label="Byaaj (% har mahina)">
                <input inputMode="numeric" value={rate} onChange={(e) => setRate(e.target.value)} className={`${inputClass} tabular-nums`} />
              </Field>
            </div>
            <Field label="Pehle ki kamaai: byaaj + jurmana (₹)" hint="Khaata apne aap ginta hai: kul bachat + kamaai − baaki loan. Naya samooh ho to 0 rakhiye.">
              <input inputMode="numeric" value={fund} onChange={(e) => setFund(e.target.value)} className={`${inputClass} tabular-nums`} />
            </Field>
            <Field label="Meeting kab hoti hai">
              <select value={frequency} onChange={(e) => setFrequency(e.target.value as GroupIn['meeting_frequency'])} className={inputClass}>
                <option value="weekly">Har hafte</option>
                <option value="fortnightly">Har 15 din</option>
                <option value="monthly">Har mahine</option>
              </select>
            </Field>
            <ErrorNote>{error}</ErrorNote>
            <Button type="submit" className="w-full py-4 text-xl" disabled={!valid || busy}>Samooh banaiye →</Button>
          </form>
          <div className="flex items-center gap-3 text-stone-400"><span className="h-px flex-1 bg-stone-200" /> ya <span className="h-px flex-1 bg-stone-200" /></div>
          <Button kind="secondary" icon={Sparkles} className="w-full" disabled={busy} onClick={onDemo}>
            Demo samooh se try karein (10 didi)
          </Button>
        </Card>
      </section>
    </AppShell>
  )
}
