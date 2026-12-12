// Which shell the app runs in. Inside the Android app, Capacitor says "android"; in a browser "web".
import { Capacitor } from '@capacitor/core'

export function onAndroid(): boolean {
  return Capacitor.getPlatform() === 'android'
}
