import { Capacitor } from '@capacitor/core'

export const KOFI_URL = 'https://ko-fi.com/devoidx'

// The Android app loads this same site. Google Play lets apps link to donations only for
// tax-exempt organisations, so every support link is hidden there.
export const canShowSupport = () => !Capacitor.isNativePlatform()
