// An Indian mobile number as she says or types it: "+91 98765 43210", "098765 43210", "9876543210".

/** The 10 digits, or null when it is not an Indian mobile number (starts 6 to 9). */
export function indianMobile(text: string): string | null {
  let digits = text.replace(/\D/g, '')
  if (digits.length === 12 && digits.startsWith('91')) digits = digits.slice(2)
  else if (digits.length === 11 && digits.startsWith('0')) digits = digits.slice(1)
  return /^[6-9]\d{9}$/.test(digits) ? digits : null
}
