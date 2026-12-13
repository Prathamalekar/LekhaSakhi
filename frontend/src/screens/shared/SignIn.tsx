// Shared SignIn (section 5): calm retry screen when a bound phone has no cached profile yet.
import { RotateCw, Unlink, WifiOff } from 'lucide-react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Button, Card } from '../../components/ui'
import { t as tt } from '../../i18n'

/** `onForget`: in a browser, unbind it so a new code can bind it again. */
export function SignIn({ reason, onRetry, onForget }: { reason: string | null; onRetry: () => void; onForget?: () => void }) {
  return (
    <AppShell micDisabled>
      <div className="mx-auto w-full max-w-xl space-y-5">
        <PageTitle title={tt('Sign in nahi ho paaya')} subtitle={tt('Phone ko server se jod kar dobara koshish kijiye.')} />
        <Card className="space-y-3">
          <span className="flex size-12 items-center justify-center rounded-2xl bg-turmeric-soft text-ink">
            <WifiOff className="size-6" aria-hidden />
          </span>
          <p className="text-[1.125rem] font-semibold text-ink">
            {reason ?? tt('Internet dekhiye aur dobara koshish kijiye.')}
          </p>
          <p className="text-[0.9375rem] text-ink-soft">
            {tt('Ek baar sign in hone ke baad app bina internet bhi chalta hai. Agar phone band kiya gaya ho to CRP se baat kijiye.')}
          </p>
        </Card>
        <Button icon={RotateCw} onClick={onRetry} className="w-full min-h-[3.5rem] text-[1.125rem]">
          {tt('Dobara koshish kijiye')}
        </Button>
        {onForget && (
          <Button kind="secondary" icon={Unlink} onClick={onForget} className="w-full">
            {tt('Is browser ko hataiye, naya code daaliye')}
          </Button>
        )}
      </div>
    </AppShell>
  )
}
