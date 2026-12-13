// What to tell her when the mic could not listen, in words she can act on (never an error code).
// On the phone the fix is in the phone's own settings or the app's "Bhasha aur awaaz"; in a browser
// it is the browser's permission or a browser that can listen.

export function micProblem(error: string, onPhone: boolean): string {
  switch (error) {
    case 'not-allowed':
    case 'service-not-allowed':
      return onPhone
        ? 'Mic ki ijaazat nahi mili. Phone ki Settings mein Lekha Sakhi ko mic ki ijaazat dijiye, ya neeche likh kar poochhiye.'
        : 'Mic ki ijaazat nahi mili. Browser mein is page ko mic ki ijaazat dijiye, ya neeche likh kar poochhiye.'
    case 'not-supported':
      return onPhone
        ? 'Is phone mein bolkar sunne ki suvidha nahi mili. Neeche likh kar poochhiye.'
        : 'Is browser mein bolkar sunne ki suvidha nahi hai. Chrome ya Edge mein kholiye, ya neeche likh kar poochhiye.'
    case 'language-unavailable':
      return 'Internet nahi hai, aur phone mein Hindi sunne ka offline pack nahi hai. Internet chalu kijiye, ya "Bhasha aur awaaz" mein Hindi pack download kijiye. Tab tak neeche likh kar poochhiye.'
    case 'network':
      return 'Internet nahi mila, isliye sun nahi paayi. Internet chalu kijiye, ya neeche likh kar poochhiye.'
    case 'busy':
      return 'Mic abhi kisi aur kaam mein hai. Thodi der baad phir boliye, ya neeche likh kar poochhiye.'
    default:
      return 'Mic nahi chala. Phir se dabaiye, ya neeche likh kar poochhiye.'
  }
}
