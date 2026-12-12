// A bound phone that could not sign in and has nothing kept from before (section 5.3). Offline
// with a kept "me" the app never comes here: it runs, and signs in when the network is back.
import { RotateCw } from 'lucide-react'
import { AppShell, PageTitle } from '../../components/AppShell'
import { Button, Card } from '../../components/ui'

export function SignIn({ reason, onRetry }: { reason: string | null; onRetry: () => void }) {
  return (
    <AppShell>
      <PageTitle title="Sign in nahi ho paaya" />
      <Card className="flex flex-col gap-3">
        <p className="text-xl">{reason ?? 'Internet dekhiye aur dobara koshish kijiye.'}</p>
        <p className="text-stone-500">Phone band kiya gaya ho to CRP se baat kijiye.</p>
      </Card>
      <Button icon={RotateCw} onClick={onRetry} className="py-4 text-xl">Dobara koshish kijiye</Button>
    </AppShell>
  )
}
