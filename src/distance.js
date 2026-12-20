export function distanceKm(a,b) {
  const rad = Math.PI / 180
  const h = Math.sin((b.latitude-a.latitude)*rad/2)**2 +
    Math.cos(a.latitude*rad)*Math.cos(b.latitude*rad)*
    Math.sin((b.longitude-a.longitude)*rad/2)**2
  return 12742*Math.asin(Math.sqrt(Math.min(1,h)))
}

export function displayDistance(a,b) {
  const km = distanceKm(a,b)
  if (km<1) return Math.round(km*1000)+' m'
  return km.toLocaleString('en-IN',{maximumFractionDigits:km<10?2:1})+' km'
}

export function parsePoint(text) {
  if (!/^[-+]?(?:\d+\.?\d*|\.\d+)\s*,\s*[-+]?(?:\d+\.?\d*|\.\d+)$/.test(text.trim())) return null
  const [latitude,longitude] = text.split(',').map(Number)
  if (Math.abs(latitude)>90 || Math.abs(longitude)>180)
    throw new Error('Latitude must be within ±90 and longitude within ±180.')
  return {latitude,longitude,name:latitude.toFixed(5)+', '+longitude.toFixed(5)}
}
