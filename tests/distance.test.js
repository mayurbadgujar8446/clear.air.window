import test from 'node:test'
import assert from 'node:assert/strict'
import {displayDistance, distanceKm, parsePoint} from '../src/distance.js'

test('distance uses the short arc, including across the date line',()=>{
  const a=parsePoint('0,179.5')
  const b=parsePoint('0,-179.5')
  assert.ok(Math.abs(distanceKm(a,b)-111.195)<.001)
  assert.equal(distanceKm(a,b),distanceKm(b,a))
  assert.equal(displayDistance(a,a),'0 m')
  assert.equal(displayDistance(a,parsePoint('0,179.501')),'111 m')
})
test('Pune ground coordinates yield the expected distance',()=>{
  assert.equal(displayDistance(parsePoint('18.502265, 73.8556715'),parsePoint('18.5150295,73.8410826')),'2.09 km')
})
test('place names and invalid coordinates are distinct',()=>{
  assert.equal(parsePoint('Mumbai, India'),null)
  assert.throws(()=>parsePoint('91, 0'))
  assert.throws(()=>parsePoint('0, -181'))
  assert.equal(parsePoint(' -4.12, +75.3 ').latitude,-4.12)
})
