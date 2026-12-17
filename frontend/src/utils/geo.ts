export interface CapturedGpsLocation {
  latitude: number
  longitude: number
  accuracy: number
  captured_at: string
}

export function haversineMeters(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number
): number {
  const R = 6371000
  const toRad = (deg: number) => (deg * Math.PI) / 180
  const dLat = toRad(lat2 - lat1)
  const dLon = toRad(lon2 - lon1)
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2
  const c = 2 * Math.atan2(Math.min(1, Math.max(-1, Math.sqrt(a))), Math.sqrt(Math.max(0, 1 - a)))
  return R * c
}

function toLocation(pos: GeolocationPosition): CapturedGpsLocation {
  return {
    latitude: pos.coords.latitude,
    longitude: pos.coords.longitude,
    accuracy: pos.coords.accuracy,
    captured_at: new Date(pos.timestamp || Date.now()).toISOString(),
  }
}

function formatGeoError(err: GeolocationPositionError): Error {
  switch (err.code) {
    case err.PERMISSION_DENIED:
      return new Error(
        'Location permission denied in Safari. Tap "aA" (or page menu) in Safari address bar → Website Settings → Location → Allow, and enable Precise Location in iPhone Settings.'
      )
    case err.POSITION_UNAVAILABLE:
      return new Error(
        'Unable to determine GPS position. Check iPhone Settings → Privacy & Security → Location Services is ON.'
      )
    case err.TIMEOUT:
      return new Error('GPS request timed out. Move near a window or outdoors and retry.')
    default:
      return new Error(err.message || 'Unable to acquire GPS location.')
  }
}

export function getCurrentCampusPosition(): Promise<CapturedGpsLocation> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      reject(new Error('Geolocation is not supported on this device or browser.'))
      return
    }

    navigator.geolocation.getCurrentPosition(
      (pos) => resolve(toLocation(pos)),
      (err) => {
        if (err.code === err.TIMEOUT || err.code === err.POSITION_UNAVAILABLE) {
          navigator.geolocation.getCurrentPosition(
            (fallbackPos) => resolve(toLocation(fallbackPos)),
            (fallbackErr) => reject(formatGeoError(fallbackErr || err)),
            {
              enableHighAccuracy: false,
              timeout: 10000,
              maximumAge: 30000,
            }
          )
          return
        }
        reject(formatGeoError(err))
      },
      {
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 10000,
      }
    )
  })
}
