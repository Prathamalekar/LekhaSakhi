// What a phone shows before it can run: not yet bound (it needs an enrolment code), or bound but
// unable to sign in. The enrolment and sign-in screens come with the Android shell (A4).
import { AppShell, PageTitle } from '../../components/AppShell'
import { Card } from '../../components/ui'

const TEXT = {
  enrol: ['Phone abhi juda nahi hai', 'CRP se 8 ankon ka code lijiye. Code daalne ki screen jaldi aa rahi hai.'],
  sign_in: ['Sign in nahi ho paaya', 'Internet dekhiye aur app dobara kholiye. Phone band kiya gaya ho to CRP se baat kijiye.'],
} as const

export function NotReady({ mode }: { mode: string }) {
  const [title, body] = TEXT[mode === 'enrol' ? 'enrol' : 'sign_in']
  return (
    <AppShell>
      <PageTitle title={title} />
      <Card><p className="text-xl">{body}</p></Card>
    </AppShell>
  )
}
