// The device key in the Android Keystore (section 6), through the DeviceKey plugin. P-256, made
// once, never exportable, StrongBox where the phone has one. The prefix is checked here and again
// in Java. Android signs in DER, which the server takes as it takes WebCrypto's r||s.
import { b64url } from '../offline/canonical'
import { checkPrefix, type DeviceKey } from './deviceKey'
import { DeviceKeyNative } from './plugins'

export function androidDeviceKey(): DeviceKey {
  return {
    ensure: () => DeviceKeyNative.ensure(),
    sign: async (prefix, data) => {
      checkPrefix(prefix)
      return (await DeviceKeyNative.sign({ prefix, data: b64url(data) })).signature
    },
  }
}

/** A revoked or reset phone forgets its key, and is enrolled again with a new one. */
export function forgetAndroidDeviceKey(): Promise<void> {
  return DeviceKeyNative.forget()
}
